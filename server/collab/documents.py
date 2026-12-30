import base64
from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from config.events import notify
from .resources import access
from .views import Conflict, body, changed, member_ids, text, uuid_field


@api_view(['POST'])
@transaction.atomic
def create(request, space_id):
    space = access(request, space_id)
    kind = text(request, 'kind')
    if kind not in ('rich', 'markdown', 'map'):
        raise ValidationError('未知文档类型')
    doc = space.documents.create(kind=kind, title=text(request, 'title'), created_by=request.user)
    changed(space)
    return Response({'id': doc.pk, 'title': doc.title, 'kind': kind, 'created_by': request.user.id}, status=201)


@api_view(['GET', 'POST', 'DELETE'])
@transaction.atomic
def updates(request, space_id, pk):
    # The space lock also orders edits against membership revocation. Yjs merges in the clients.
    space = access(request, space_id)
    doc = get_object_or_404(space.documents, pk=pk)
    if request.method == 'DELETE':
        # Legacy documents without a recorded creator fall back to the space owner.
        creator = doc.created_by_id or space.owner_id
        if request.user.id != creator:
            raise PermissionDenied('仅创建者可删除该文档')
        doc.delete()
        notify(member_ids(space_id), 'document.deleted', {'id': str(pk)})
        changed(space)
        return Response(status=204)
    if request.method == 'GET':
        after = serializers.IntegerField(min_value=0, max_value=doc.revision).run_validation(request.GET.get('after', 0))
        epoch = doc.epoch
        if 'epoch' in request.GET:
            epoch = serializers.IntegerField(min_value=1, max_value=doc.epoch).run_validation(request.GET['epoch'])
        items = []
        size = 0
        for rev, payload in doc.updates.filter(epoch=epoch, revision__gt=after).order_by('revision').values_list('revision','payload')[:100].iterator(chunk_size=4):
            items.append({'revision': rev, 'data': base64.b64encode(payload).decode('ascii')})
            size += len(payload)
            if size >= 512 * 1024:
                break
        return Response({'items': items, 'revision': doc.revision, 'epoch': doc.epoch})
    if 'epoch' in body(request) and body(request)['epoch'] != doc.epoch:
        raise Conflict('文档已被恢复到其他版本，请重新同步后再提交')
    op_id = uuid_field(request, 'op_id')
    try:
        payload = base64.b64decode(text(request, 'data', 1400000), validate=True)
    except ValueError:
        raise ValidationError('文档更新编码无效')
    old = doc.updates.filter(op_id=op_id).first()
    if old:
        if old.actor_id != request.user.pk or old.payload != payload:
            raise Conflict('重复使用操作编号')
        return Response({'revision': old.revision})
    if not 2 <= len(payload) <= 1024**2 or doc.byte_count + len(payload) > 16 * 1024**2:
        raise ValidationError('单次更新限 1 MiB，每份文档累计更新限 16 MiB，请拆分内容')
    doc.revision += 1
    doc.byte_count += len(payload)
    doc.save(update_fields=['revision', 'byte_count'])
    doc.updates.create(revision=doc.revision, epoch=doc.epoch, actor=request.user, op_id=op_id,
                       payload=payload, size=len(payload))
    notify(member_ids(space_id), 'document.changed', {'id': str(pk), 'revision': doc.revision, 'epoch': doc.epoch})
    return Response({'revision': doc.revision}, status=201)


@api_view(['GET'])
@transaction.atomic
def versions(request, space_id, pk):
    space = access(request, space_id)
    doc = get_object_or_404(space.documents, pk=pk)
    try:
        after = int(request.query_params.get('after', 0))
        limit = int(request.query_params.get('limit', 50))
        if not 0 <= after <= doc.revision or not 1 <= limit <= 100:
            raise ValueError
    except ValueError:
        raise ValidationError('版本游标或分页大小无效')
    page = list(doc.updates.filter(revision__gt=after).order_by('revision')
                .select_related('actor').defer('payload')[:limit + 1])
    items = [{'revision': r.revision, 'epoch': r.epoch, 'actor_id': r.actor_id, 'actor': r.actor.username,
              'created_at': r.created_at.isoformat(), 'bytes': r.size} for r in page[:limit]]
    cursor = items[-1]['revision'] if items else after
    return Response({'items': items, 'revision': doc.revision, 'epoch': doc.epoch,
                     'next_cursor': cursor, 'has_more': len(page) > limit})


@api_view(['POST'])
@transaction.atomic
def restore_document(request, space_id, pk):
    # Yjs merges cannot delete history, so a restore starts a new epoch whose first
    # update is the full-state snapshot built by the requesting client.
    space = access(request, space_id)
    doc = get_object_or_404(space.documents.select_for_update(), pk=pk)
    target_rev = serializers.IntegerField(min_value=1, max_value=doc.revision).run_validation(body(request).get('revision'))
    if not doc.updates.filter(revision=target_rev).exists():
        raise ValidationError('没有这个版本')
    op_id = uuid_field(request, 'op_id') if 'op_id' in body(request) else uuid4()
    old = doc.updates.filter(op_id=op_id).first()
    if old:
        return Response({'revision': old.revision, 'epoch': old.epoch})
    try:
        payload = base64.b64decode(text(request, 'data', 4200000), validate=True)
    except ValueError:
        raise ValidationError('恢复快照编码无效')
    if not 2 <= len(payload) <= 3 * 1024**2:
        raise ValidationError('恢复快照须在 2 字节到 3 MiB 之间')
    doc.epoch += 1
    doc.revision += 1
    doc.byte_count = len(payload)
    doc.save(update_fields=['epoch', 'revision', 'byte_count'])
    doc.updates.create(revision=doc.revision, epoch=doc.epoch, actor=request.user, op_id=op_id,
                       payload=payload, size=len(payload))
    notify(member_ids(space_id), 'document.changed', {'id': str(pk), 'revision': doc.revision, 'epoch': doc.epoch})
    return Response({'revision': doc.revision, 'epoch': doc.epoch}, status=201)


@api_view(['POST', 'DELETE'])
@transaction.atomic
def readers(request, space_id, pk):
    space = access(request, space_id)
    doc = get_object_or_404(space.documents, pk=pk)
    expired = doc.readers.filter(seen__lt=timezone.now() - timedelta(seconds=40)).delete()[0]
    key = {'connection_id': uuid_field(request, 'connection_id'), 'user': request.user}
    if request.method == 'DELETE':
        modified = doc.readers.filter(**key).delete()[0]
    else:
        _, modified = doc.readers.update_or_create(**key)
    names = list(doc.readers.order_by('user_id').values_list('user__username', flat=True).distinct())
    data = {'id': str(pk), 'names': names}
    if expired or modified:
        notify(member_ids(space_id), 'document.readers', data)
    return Response(data)
