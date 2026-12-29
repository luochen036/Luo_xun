import base64
from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from config.events import notify
from .resources import access
from .views import Conflict, changed, member_ids, text, uuid_field


@api_view(['POST'])
@transaction.atomic
def create(request, space_id):
    space = access(request, space_id)
    kind = text(request, 'kind')
    if kind not in ('rich', 'markdown', 'map'):
        raise ValidationError('未知文档类型')
    doc = space.documents.create(kind=kind, title=text(request, 'title'))
    changed(space)
    return Response({'id': doc.pk, 'title': doc.title, 'kind': kind}, status=201)


@api_view(['GET', 'POST'])
@transaction.atomic
def updates(request, space_id, pk):
    # The space lock also orders edits against membership revocation. Yjs merges in the clients.
    space = access(request, space_id)
    doc = get_object_or_404(space.documents, pk=pk)
    if request.method == 'GET':
        after = serializers.IntegerField(min_value=0, max_value=doc.revision).run_validation(request.GET.get('after', 0))
        items = []
        size = 0
        for rev, payload in doc.updates.filter(revision__gt=after).order_by('revision').values_list('revision','payload')[:100].iterator(chunk_size=4):
            items.append({'revision': rev, 'data': base64.b64encode(payload).decode('ascii')})
            size += len(payload)
            if size >= 512 * 1024:
                break
        return Response({'items': items, 'revision': doc.revision})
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
    doc.updates.create(revision=doc.revision, actor=request.user, op_id=op_id, payload=payload)
    notify(member_ids(space_id), 'document.changed', {'id': str(pk), 'revision': doc.revision})
    return Response({'revision': doc.revision}, status=201)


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
