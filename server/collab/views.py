import json
import logging
from datetime import timedelta
from uuid import UUID, uuid4

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from config.events import notify
from .models import Document, DocumentReader, Presence, Sheet, Space, SpaceMember, blank_sheet

log = logging.getLogger(__name__)


class Conflict(APIException):
    status_code = 409


def body(request):
    if not isinstance(request.data, dict):
        raise ValidationError('请提交 JSON 对象')
    return request.data


def text(request, field, limit=80):
    value = body(request).get(field)
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValidationError(f'请输入 1–{limit} 个字符')
    return value.strip()


def uuid_field(request, field):
    try:
        return UUID(text(request, field, 36))
    except ValueError:
        raise ValidationError('需要有效的 UUID')


def member_ids(space_id):
    return list(SpaceMember.objects.filter(space_id=space_id, joined_at__isnull=False)
                .values_list('user_id', flat=True))


def changed(space, *extra):
    notify(list(set(member_ids(space.id)).union(extra)), 'space.changed', {'space_id': str(space.id)})


@api_view(['GET', 'POST'])
@transaction.atomic
def spaces(request):
    if request.method == 'POST':
        space = Space.objects.create(name=text(request, 'name'), owner=request.user)
        space.members.create(user=request.user, joined_at=timezone.now())
        changed(space)
        return Response({'id': str(space.id)}, status=201)
    mine = request.user.spacemember_set.select_related('space__owner').order_by('space__created_at')
    invites = [{'id': str(m.space_id), 'name': m.space.name, 'owner': m.space.owner.username}
               for m in mine if not m.joined_at]
    joined = Space.objects.filter(pk__in=[m.space_id for m in mine if m.joined_at]).order_by('created_at')
    result = []
    for space in joined.prefetch_related(
        Prefetch('members', queryset=SpaceMember.objects.select_related('user').order_by('pk')),
        Prefetch('sheets', queryset=Sheet.objects.only('space_id', 'title', 'created_by').order_by('created_at')),
        Prefetch('documents', queryset=Document.objects.select_related('created_by')),
    ):
        result.append({
            'id': str(space.id), 'name': space.name, 'owner_id': space.owner_id,
            'members': [{'id': m.user_id, 'username': m.user.username, 'pending': not m.joined_at}
                        for m in space.members.all() if m.joined_at or space.owner_id == request.user.id],
            'sheets': [{'id': str(s.id), 'title': s.title, 'created_by': s.created_by_id} for s in space.sheets.all()],
            'documents': [{'id': str(d.id), 'title': d.title, 'kind': d.kind,
                           'created_by': d.created_by_id or space.owner_id,
                           'creator': d.created_by.username if d.created_by else space.owner.username}
                          for d in sorted(space.documents.all(), key=lambda d: d.created_at, reverse=True)],
        })
    return Response({'spaces': result, 'invites': invites})


def locked_space(space_id, owner=None):
    query = Space.objects.select_for_update()
    if owner:
        query = query.filter(owner=owner)
    space = query.filter(pk=space_id).first()
    if not space:
        raise NotFound('空间不可用或没有权限')
    return space


@api_view(['POST'])
@transaction.atomic
def invite(request, space_id):
    space = locked_space(space_id, request.user)
    user = User.objects.filter(username=text(request, 'username', 150), is_active=True).first()
    if not user:
        raise NotFound('没有找到该用户')
    _, created = space.members.get_or_create(user=user)
    if not created:
        raise Conflict('对方已在空间或邀请中')
    changed(space, user.id)
    return Response(status=204)


@api_view(['POST'])
@transaction.atomic
def accept(request, space_id):
    space = locked_space(space_id)
    if not space.members.filter(user=request.user, joined_at=None).update(joined_at=timezone.now()):
        raise NotFound('没有待确认的邀请')
    changed(space)
    return Response(status=204)


@api_view(['DELETE'])
@transaction.atomic
def remove(request, space_id, user_id):
    space = locked_space(space_id, request.user)
    if user_id == space.owner_id:
        raise Conflict('不可移除空间所有者')
    # Serialize revocation with edits and heartbeats; new sheets also lock the space.
    sheets = list(space.sheets.select_for_update().only('presence_version').order_by('id'))
    if not space.members.filter(user_id=user_id).delete()[0]:
        raise NotFound('成员不存在')
    DocumentReader.objects.filter(document__space=space, user_id=user_id).delete()
    for sheet in sheets:
        if sheet.connections.filter(user_id=user_id).delete()[0]:
            participants(sheet, True)
    changed(space, user_id)
    return Response(status=204)


@api_view(['POST'])
@transaction.atomic
def create_sheet(request, space_id):
    space = locked_space(space_id)
    if request.user.id not in member_ids(space.id):
        raise NotFound('空间不可用或没有权限')
    sheet = space.sheets.create(title=text(request, 'title'), created_by=request.user)
    changed(space)
    return Response({'id': str(sheet.id)}, status=201)


def authorized(request, sheet_id, lock=False):
    query = Sheet.objects.select_for_update() if lock else Sheet.objects.all()
    sheet = query.filter(pk=sheet_id).first()
    if not sheet or request.user.id not in member_ids(sheet.space_id):
        raise NotFound('表格不可用或没有权限')
    return sheet


@api_view(['GET', 'DELETE'])
@transaction.atomic
def snapshot(request, sheet_id):
    sheet = authorized(request, sheet_id, lock=request.method == 'DELETE')
    if request.method == 'DELETE':
        if sheet.created_by_id != request.user.pk:
            raise PermissionDenied('仅创建者可删除该表格')
        space = sheet.space
        sheet.delete()
        changed(space)
        return Response(status=204)
    return Response({'id': str(sheet.id), 'title': sheet.title, 'revision': sheet.revision, **sheet.state})


def participants(sheet, broadcast):
    users = list(User.objects.filter(presence__sheet=sheet).order_by('id').values('id', 'username').distinct())
    if broadcast:
        sheet.presence_version += 1
        sheet.save(update_fields=['presence_version'])
    data = {'sheet_id': str(sheet.id), 'users': users, 'version': sheet.presence_version}
    if broadcast:
        notify([u['id'] for u in users], 'sheet.presence.snapshot', data)
    return data


@api_view(['POST', 'DELETE'])
@transaction.atomic
def presence(request, sheet_id):
    sheet = authorized(request, sheet_id, lock=True)
    expired = sheet.connections.filter(seen__lt=timezone.now() - timedelta(seconds=40)).delete()[0]
    key = dict(sheet=sheet, user=request.user, connection_id=uuid_field(request, 'connection_id'))
    if request.method == 'DELETE':
        modified = Presence.objects.filter(**key).delete()[0]
    else:
        _, modified = Presence.objects.update_or_create(**key)
    return Response(participants(sheet, expired or modified))


def target(axis, value):
    if type(value) is not int or value <= 0:
        raise ValidationError('行列 ID 必须为正整数')
    if value not in axis:
        raise Conflict('TARGET_DELETED：行或列已不存在，请刷新表格', code='TARGET_DELETED')
    return value


def apply(state, op, next_axis_id):
    kind = op.get('type')
    cells = state['cells']
    if kind in ('set_cell', 'clear_cell'):
        row = target(state['rows'], op.get('row_id'))
        col = target(state['columns'], op.get('col_id'))
        key = f'{row}:{col}'
        if kind == 'set_cell':
            value = op.get('value')
            if not isinstance(value, str) or not 1 <= len(value) <= 1000:
                raise ValidationError('单元格内容须为 1–1000 个字符，清空请使用 clear_cell')
            cells[key] = value
        else:
            cells.pop(key, None)
        return next_axis_id
    if kind not in ('insert_row', 'insert_column', 'delete_row', 'delete_column'):
        raise ValidationError('未知的表格操作')
    row_axis = kind.endswith('_row')
    axis = state['rows' if row_axis else 'columns']
    if kind.startswith('insert'):
        if len(axis) >= (200 if row_axis else 52):
            raise ValidationError('表格最多 200 行、52 列')
        after = op.get('after_id')
        index = len(axis) if after is None else axis.index(target(axis, after)) + 1
        # Never reuse IDs, including after deletion. The accepted log carries assigned IDs.
        # Replayed historical ops already carry their assigned ID.
        if 'id' not in op:
            op['id'] = next_axis_id
            next_axis_id += 1
        axis.insert(index, op['id'])
    else:
        value = target(axis, op.get('row_id' if row_axis else 'col_id'))
        if len(axis) == 1:
            raise Conflict('至少保留一行和一列')
        axis.remove(value)
        index = 0 if row_axis else 1
        state['cells'] = {k: v for k, v in cells.items() if k.split(':')[index] != str(value)}
    return next_axis_id


def event(record):
    return {'sheet_id': str(record.sheet_id), 'revision': record.revision,
            'actor_id': record.actor_id, 'op_id': str(record.op_id), 'ops': record.operations,
            'committed_at': record.committed_at.isoformat()}


@api_view(['POST'])
@transaction.atomic
def operations(request, sheet_id):
    sheet = authorized(request, sheet_id, lock=True)
    op_id = uuid_field(request, 'op_id')
    ops = body(request).get('ops')
    if not isinstance(ops, list) or not 1 <= len(ops) <= 100 or any(
        not isinstance(op, dict) or op.keys() - {'type', 'row_id', 'col_id', 'after_id', 'value'}
        for op in ops
    ) or len(json.dumps(ops)) > 65536:
        raise ValidationError('请提交 1–100 个操作，批次编码上限为 64 KiB')
    old = sheet.revisions.filter(op_id=op_id).first()
    if old:
        original = [{k: v for k, v in item.items() if k != 'id'} for item in old.operations]
        if old.actor_id != request.user.id or original != ops:
            raise Conflict('操作编号已用于其他提交')
        return Response(event(old))
    for op in ops:
        sheet.next_axis_id = apply(sheet.state, op, sheet.next_axis_id)
    if len(json.dumps(sheet.state)) > 524288:
        raise ValidationError('表格内容已超过 512 KiB 编码上限，请拆分表格')
    sheet.revision += 1
    sheet.save(update_fields=['state', 'next_axis_id', 'revision', 'updated_at'])
    data = event(sheet.revisions.create(revision=sheet.revision, actor=request.user, op_id=op_id, operations=ops))
    notify(member_ids(sheet.space_id), 'sheet.revised', data)
    transaction.on_commit(lambda: log.info('sheet.revised sheet=%s revision=%s actor=%s op_id=%s',
                                           sheet_id, sheet.revision, request.user.id, op_id))
    return Response(data)


@api_view(['GET'])
def revisions(request, sheet_id):
    sheet = authorized(request, sheet_id)
    try:
        after = int(request.query_params.get('after_rev', 0))
        limit = int(request.query_params.get('limit', 50))
        if not 0 <= after <= sheet.revision or not 1 <= limit <= 100:
            raise ValueError
    except ValueError:
        raise ValidationError('修订游标或分页大小无效')
    page = sheet.revisions.filter(revision__gt=after, revision__lte=sheet.revision).order_by('revision')[:limit]
    items = [event(r) for r in page]
    cursor = items[-1]['revision'] if items else after
    return Response({'items': items, 'revision': sheet.revision, 'next_cursor': cursor,
                     'has_more': cursor < sheet.revision})


def replay(sheet, upto):
    """Rebuild the state at a historical revision from the accepted operation log."""
    state = blank_sheet()
    next_axis_id = 17
    for record in sheet.revisions.filter(revision__lte=upto).order_by('revision'):
        ops = record.operations
        if len(ops) == 1 and ops[0].get('type') == 'restore':
            state = replay(sheet, ops[0]['to_revision'])
            continue
        for op in ops:
            next_axis_id = apply(state, op, next_axis_id)
    return state


@api_view(['GET'])
def snapshot_at(request, sheet_id):
    sheet = authorized(request, sheet_id)
    try:
        revision = int(request.query_params.get('revision', sheet.revision))
        if not 0 <= revision <= sheet.revision:
            raise ValueError
    except ValueError:
        raise ValidationError('修订号无效')
    return Response({'id': str(sheet.id), 'title': sheet.title, 'revision': revision, **replay(sheet, revision)})


@api_view(['POST'])
@transaction.atomic
def restore_sheet(request, sheet_id):
    sheet = authorized(request, sheet_id, lock=True)
    try:
        target_rev = int(body(request).get('revision'))
        if not 0 <= target_rev < sheet.revision:
            raise ValueError
    except (TypeError, ValueError):
        raise ValidationError('请选择一个早于当前修订的历史版本')
    if target_rev and not sheet.revisions.filter(revision=target_rev).exists():
        raise ValidationError('没有这个版本')
    op_id = uuid_field(request, 'op_id') if 'op_id' in body(request) else uuid4()
    old = sheet.revisions.filter(op_id=op_id).first()
    if old:
        return Response(event(old))
    state = replay(sheet, target_rev)
    if len(json.dumps(state)) > 524288:
        raise ValidationError('历史快照超过 512 KiB 编码上限')
    # The restore is a fresh revision so every client syncs it through the normal log/snapshot path.
    sheet.revision += 1
    sheet.state = state
    sheet.save(update_fields=['state', 'revision', 'updated_at'])
    data = event(sheet.revisions.create(revision=sheet.revision, actor=request.user, op_id=op_id,
                                        operations=[{'type': 'restore', 'to_revision': target_rev}]))
    notify(member_ids(sheet.space_id), 'sheet.revised', data)
    return Response(data, status=201)
