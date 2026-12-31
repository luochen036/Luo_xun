from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from config.events import notify
from accounts.presence import effective
from files.models import FileObject, Transfer, TransferEvent
from files.views import stream_file, transfer_data
from .models import Conversation, FriendRequest, Friendship, Message

ATTACHMENT_FOLDER = 'application/vnd.luoxun.folder-v1'


class Invitation(serializers.Serializer):
    to_user_id = serializers.IntegerField(min_value=1, max_value=2147483647)


class Members(serializers.Serializer):
    member_ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=2147483647),
                                       min_length=1, max_length=100)


class NewChat(Members):
    type = serializers.ChoiceField(choices=['group', 'direct'])
    name = serializers.CharField(max_length=64, required=False)


class Text(serializers.Serializer):
    client_msg_id = serializers.UUIDField()
    content = serializers.CharField(max_length=4000, trim_whitespace=False, required=False, allow_blank=True, default='')
    file_id = serializers.UUIDField(required=False)

    def validate(self, attrs):
        if not attrs.get('content', '').strip() and not attrs.get('file_id'):
            raise ValidationError('请输入有效文本或选择附件')
        return attrs


class Cursor(serializers.Serializer):
    limit = serializers.IntegerField(min_value=1, max_value=100, default=50)
    after_seq = serializers.IntegerField(min_value=0, max_value=2**63 - 1, required=False)
    before_seq = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)


def validated(schema, data):
    form = schema(data=data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def person(user):
    return {'id': user.id, 'username': user.username}


@api_view(['GET'])
def users(request):
    query = request.query_params.get('q', '').strip()
    if not query or len(query) > 150:
        return Response([])
    matches = User.objects.filter(is_active=True, username__icontains=query).exclude(pk=request.user.pk)
    return Response(list(matches.order_by('username').values('id', 'username')[:30]))


def contacts(user):
    return User.objects.filter(Q(higher_friends__user_high=user) | Q(lower_friends__user_low=user),
                               is_active=True).distinct()


@api_view(['GET'])
def friends(request):
    return Response([{**person(user), **effective(user.pk)} for user in contacts(request.user).order_by('username')])


@api_view(['GET', 'POST'])
@transaction.atomic
def requests(request):
    me = request.user
    pending = FriendRequest.objects.filter(status='pending')
    if request.method == 'GET':
        rows = pending.filter(Q(from_user=me) | Q(to_user=me)).select_related('from_user', 'to_user')
        return Response([{'id': r.pk, 'from_user': person(r.from_user), 'to_user': person(r.to_user)}
                         for r in rows.order_by('-pk')])

    target = validated(Invitation, request.data)['to_user_id']
    if target == me.pk:
        raise ValidationError('不能添加自己')
    pair = sorted([me.pk, target])
    # Lock the same existing rows in the same order even for opposite-direction applications.
    locked = User.objects.select_for_update().filter(pk__in=pair, is_active=True).order_by('pk')
    if list(locked.values_list('pk', flat=True)) != pair:
        raise ValidationError('用户不存在')
    if pending.filter(from_user_id__in=pair, to_user_id__in=pair).exists():
        raise ValidationError('已有待处理的好友申请')
    if contacts(me).filter(pk=target).exists():
        raise ValidationError('已经是好友')
    row = FriendRequest.objects.create(from_user=me, to_user_id=target)
    notify(pair, 'friends.changed', {})
    return Response({'id': row.pk}, status=201)


@api_view(['POST'])
@transaction.atomic
def respond(request, pk, action):
    states = {'accept': 'accepted', 'reject': 'rejected', 'cancel': 'cancelled'}
    if action not in states:
        raise ValidationError('操作无效')
    rows = FriendRequest.objects.select_for_update().filter(status='pending')
    actor = 'from_user' if action == 'cancel' else 'to_user'
    row = get_object_or_404(rows, pk=pk, **{actor: request.user})
    low, high = sorted([row.from_user_id, row.to_user_id])
    if action == 'accept':
        Friendship.objects.create(user_low_id=low, user_high_id=high)
    row.status = states[action]
    row.responded_at = timezone.now()
    row.save(update_fields=['status', 'responded_at'])
    notify([low, high], 'friends.changed', {})
    return Response({'status': row.status})


def describe(chat, me):
    people = [person(u) for u in chat.members.all()]
    name = chat.name if chat.type == 'group' else next(u['username'] for u in people if u['id'] != me.pk)
    return {'id': chat.pk, 'name': name, 'type': chat.type, 'members': people,
            'owner_id': chat.owner_id, 'latest_seq': chat.next_seq}


def check_members(me, ids):
    if contacts(me).filter(pk__in=ids).count() != len(ids):
        raise ValidationError('仅可选择不重复的好友')


@api_view(['GET', 'POST'])
@transaction.atomic
def conversations(request):
    me = request.user
    if request.method == 'GET':
        rows = me.chats.prefetch_related('members').order_by('-pk')
        return Response([describe(chat, me) for chat in rows])

    data = validated(NewChat, request.data)
    ids = data['member_ids']
    check_members(me, ids)
    if data['type'] == 'direct':
        if len(ids) != 1:
            raise ValidationError('单聊只能选择一位好友')
        low, high = sorted([me.pk, ids[0]])
        chat, created = Conversation.objects.get_or_create(direct_key=f'{low}:{high}', defaults={'type': 'direct'})
        if not created:
            return Response(describe(chat, me))
    else:
        if len(ids) < 2 or not data.get('name'):
            raise ValidationError('请填写群名并至少选择两位好友')
        chat = Conversation.objects.create(type='group', name=data['name'], owner=me)
    chat.members.add(me.pk, *ids)
    notify([me.pk, *ids], 'conversation.changed', {'id': chat.pk})
    return Response(describe(chat, me), status=201)


@api_view(['POST'])
@transaction.atomic
def members(request, pk):
    chat = get_object_or_404(Conversation.objects.select_for_update(), pk=pk, owner=request.user, type='group')
    ids = validated(Members, request.data)['member_ids']
    check_members(request.user, ids)
    chat.members.add(*ids)
    result = describe(chat, request.user)
    notify([u['id'] for u in result['members']], 'conversation.changed', {'id': pk})
    return Response(result)


def attachment(file):
    if not file:
        return None
    folder = file.mime == ATTACHMENT_FOLDER
    return {'name': file.name, 'size': file.size, 'mime': file.mime, 'folder': folder,
            'image': not folder and file.mime.startswith('image/'), 'server_sha256': file.server_sha256}


def serialize(msg):
    return {'id': msg.pk, 'conversation_id': msg.conversation_id, 'seq': msg.seq,
            'sender_id': msg.sender_id, 'client_msg_id': str(msg.client_msg_id),
            'content': msg.content, 'attachment': attachment(msg.file),
            'created_at': msg.created_at.isoformat()}


@api_view(['GET', 'POST'])
def messages(request, pk):
    if request.method == 'POST':
        return send(request.user, pk, validated(Text, request.data))
    chat = get_object_or_404(request.user.chats, pk=pk)
    params = validated(Cursor, request.query_params)
    limit = params['limit']
    rows = chat.message_set.select_related('file')
    if 'after_seq' in params:
        if 'before_seq' in params:
            raise ValidationError('每次只能指定一个方向')
        rows = rows.filter(seq__gt=params['after_seq']).order_by('seq')
    else:
        if 'before_seq' in params:
            rows = rows.filter(seq__lt=params['before_seq'])
        rows = rows.order_by('-seq')
    page = list(rows[:limit + 1])
    return Response({'items': [serialize(m) for m in page[:limit]], 'has_more': len(page) > limit,
                     'next_cursor': page[limit - 1].seq if len(page) > limit else None})


def visible_message(request, pk):
    return get_object_or_404(Message.objects.select_related('file'), pk=pk, conversation__members=request.user)


@api_view(['GET'])
def message_attachment(request, pk):
    message = visible_message(request, pk)
    if not message.file_id:
        raise NotFound('消息没有附件')
    file = message.file
    if file.state != 'ready':
        return Response({'detail': '附件尚未就绪'}, status=409)
    inline = file.mime != ATTACHMENT_FOLDER and file.mime.startswith('image/')
    return stream_file(request, file, file.name, None, inline=inline)


@api_view(['GET'])
@transaction.atomic
def attachment_transfer(request, pk):
    message = visible_message(request, pk)
    if not message.file_id:
        raise NotFound('消息没有附件')
    if message.file.state != 'ready':
        return Response({'detail': '附件尚未就绪'}, status=409)
    if message.sender_id == request.user.pk:
        return Response({'detail': '发送者无需生成下载任务'}, status=400)
    item, created = Transfer.objects.get_or_create(file=message.file, recipient=request.user)
    if created:
        TransferEvent.objects.create(transfer=item, actor=message.sender, event_type='created')
    return Response(transfer_data(item))


@transaction.atomic
def send(me, pk, data):
    chat = get_object_or_404(Conversation.objects.select_for_update(), pk=pk)
    recipients = list(chat.members.values_list('pk', flat=True))
    if me.pk not in recipients:
        raise PermissionDenied('无权向该会话发送消息')
    file = None
    if data.get('file_id'):
        file = FileObject.objects.filter(pk=data['file_id'], owner=me, state='ready').first()
        if not file:
            raise ValidationError('附件尚未上传完成或不属于当前账号')
    content = data.get('content', '')
    # Only advance the sequence for a fresh insert. The sender key spans conversations.
    msg, created = Message.objects.get_or_create(
        sender=me, client_msg_id=data['client_msg_id'],
        defaults={'conversation': chat, 'seq': chat.next_seq + 1, 'content': content, 'file': file},
    )
    if msg.conversation_id != pk or msg.content != content or msg.file_id != (file.pk if file else None):
        return Response({'detail': '消息标识已用于其他内容'}, status=409)
    result = serialize(msg)
    if created:
        chat.next_seq = msg.seq
        chat.save(update_fields=['next_seq'])
        if file:
            for recipient in recipients:
                if recipient == me.pk:
                    continue
                transfer, made = Transfer.objects.get_or_create(file=file, recipient_id=recipient)
                if made:
                    TransferEvent.objects.create(transfer=transfer, actor=me, event_type='created')
        notify(recipients, 'message.created', result)
    return Response(result, status=201 if created else 200)
