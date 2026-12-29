import re
from pathlib import PurePath
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from config.events import notify
from files.models import FileObject
from files.views import stream_file
from .models import Resource
from .views import Conflict, body, locked_space, member_ids


def access(request, space_id):
    # Serialize tree mutations with each other and membership changes, including at the root.
    space = locked_space(space_id)
    if request.user.pk not in member_ids(space_id):
        raise NotFound('空间不可用或没有权限')
    return space


def describe(row):
    file = row.file
    return dict(id=row.pk, parent=row.parent_id, name=row.name, creator=row.creator.username,
                updated=row.updated_at.isoformat(), file_id=row.file_id, size=file.size if file else 0,
                server_sha256=file.server_sha256 if file else '',
                folder=bool(file and file.mime == 'application/vnd.luoxun.folder-v1'))


def save_entry(space, row, data):
    row.name = serializers.CharField(max_length=255).run_validation(data.get('name', row.name))
    if re.search(r'[/\\:*?"<>|\x00-\x1f\x7f]|\.$', row.name) or re.match(
            r'^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *(\.|$)', row.name, re.I):
        raise ValidationError('名称含非法字符或系统保留名称')
    parent_id = serializers.UUIDField(allow_null=True).run_validation(data.get('parent', row.parent_id))
    row.parent = get_object_or_404(space.resources, pk=parent_id, file=None) if parent_id else None
    node = row.parent
    while node:
        if node.pk == row.pk:
            raise Conflict('不能移动到自身或子目录中')
        node = node.parent
    siblings = space.resources.filter(parent=row.parent).exclude(pk=row.pk)
    if siblings.filter(name__iexact=row.name).exists():
        if not row._state.adding or not row.file_id:
            raise Conflict('此位置已有同名项目，请换个名称或位置')
        suffix = PurePath(row.name).suffix if not row.file.mime.endswith('.folder-v1') else ''
        stem = row.name.removesuffix(suffix)
        used = {n.casefold() for n in siblings.values_list('name', flat=True)}
        for n in range(2, len(used) + 3):
            tail = f' ({n}){suffix}'
            if len(tail) >= 255:
                raise Conflict('扩展名过长，请先在本地改名')
            candidate = stem[:255-len(tail)] + tail
            if candidate.casefold() not in used and not siblings.filter(name__iexact=candidate).exists():
                row.name = candidate
                break
        else:
            raise Conflict('请先在本地改名')
    row.save()


def broadcast(space):
    notify(member_ids(space.pk), 'resources.changed', {'space_id': str(space.pk)})


@api_view(['GET', 'POST'])
@transaction.atomic
def library(request, space_id):
    space = access(request, space_id)
    if request.method == 'GET':
        rows = space.resources.select_related('file', 'creator').order_by('name')
        return Response([describe(row) for row in rows])
    data = body(request)
    row = Resource(space=space, creator=request.user)
    if 'file_id' in data:
        file_id = serializers.UUIDField().run_validation(data['file_id'])
        row.file = get_object_or_404(FileObject.objects.select_for_update(), pk=file_id, owner=request.user, state='ready')
        previous = Resource.objects.filter(file=row.file).first()
        if previous:
            if previous.space_id != space.pk:
                raise Conflict('该上传已发布至其他空间')
            return Response(describe(previous))
        row.name = row.file.name
    elif data.get('kind') != 'directory':
        raise ValidationError('请指定文件或新建目录')
    save_entry(space, row, data)
    broadcast(space)
    return Response(describe(row), status=201)


@api_view(['POST', 'DELETE'])
@transaction.atomic
def change(request, space_id, pk):
    space = access(request, space_id)
    row = get_object_or_404(space.resources, pk=pk)
    data = body(request)
    if data.get('updated') != row.updated_at.isoformat():
        raise Conflict('项目已被其他成员修改，请核对后再操作')
    if request.method == 'DELETE':
        if row.children.exists():
            raise Conflict('请先移走或删除目录中的项目')
        row.delete()
    else:
        save_entry(space, row, data)
    broadcast(space)
    return Response(status=204)


@api_view(['GET'])
@transaction.atomic
def download(request, space_id, pk):
    space = access(request, space_id)
    row = get_object_or_404(space.resources.select_related('file'), pk=pk, file__state='ready')
    return stream_file(request, row.file, row.name)
