import hashlib
import re
from contextlib import nullcontext
from functools import wraps
from threading import RLock

from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import Q
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.http import content_disposition_header
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from config.events import notify
from .models import FileObject, Transfer, TransferEvent, UploadChunk, UploadSession

CHUNK_SIZE = 4 * 1024**2
MAX_SIZE = 512 * 1024**2
BLOCK = 256 * 1024
# ponytail: SQLite has no row locks; single-process development only. MySQL locks per row.
_sqlite_lock = RLock()


def atomic(view):
    @wraps(view)
    def run(*args, **kwargs):
        with _sqlite_lock if connection.vendor == 'sqlite' else nullcontext():
            with transaction.atomic():
                return view(*args, **kwargs)
    return run


class NewUpload(serializers.Serializer):
    name = serializers.RegexField(r'\A(?!\.{1,2}\Z)[^/\\:\x00-\x1f\x7f]+\Z', max_length=255)
    mime = serializers.CharField(max_length=255, default='', allow_blank=True)
    size = serializers.IntegerField(min_value=0)


class Digest(serializers.Serializer):
    sha256 = serializers.RegexField(r'\A[a-fA-F0-9]{64}\Z')


class NewTransfer(serializers.Serializer):
    file_id = serializers.UUIDField()
    recipient_id = serializers.IntegerField(min_value=1, max_value=2**31 - 1)


def validated(schema, data):
    fields = schema(data=data)
    fields.is_valid(raise_exception=True)
    return fields.validated_data


def conflict(message):
    return Response({'detail': message}, status=409)


def snapshot(upload):
    indices = list(upload.chunks.order_by('chunk_index').values_list('chunk_index', flat=True))
    return {
        'upload_id': str(upload.pk), 'file_id': str(upload.file_id),
        'name': upload.file.name, 'size': upload.file.size, 'chunk_size': upload.chunk_size,
        'total_chunks': upload.total_chunks, 'received_bytes': upload.received_bytes,
        'received_indices': indices, 'missing_indices': sorted(set(range(upload.total_chunks)) - set(indices)),
        'status': upload.status, 'server_sha256': upload.file.server_sha256,
        'expires_at': upload.expires_at,
    }


@api_view(['POST'])
@atomic
def create_upload(request):
    fields = validated(NewUpload, request.data)
    size = fields['size']
    from ops.settings_store import get_setting
    limit_mb = get_setting('max_upload_mb')
    if size > limit_mb * 1024 ** 2:
        return Response({'detail': f'文件不能超过 {limit_mb} MiB（当前管理员上传上限）'}, status=413)
    file = FileObject.objects.create(owner=request.user, **fields)
    upload = UploadSession.objects.create(file=file, chunk_size=CHUNK_SIZE,
                                          total_chunks=(size + CHUNK_SIZE - 1) // CHUNK_SIZE)
    TransferEvent.objects.create(upload=upload, actor=request.user, event_type='initialized',
                                 detail={'size': size, 'chunk_size': CHUNK_SIZE})
    return Response(snapshot(upload), status=201)


def locked_upload(request, upload_id):
    upload = get_object_or_404(UploadSession.objects.select_related('file').select_for_update(),
                               pk=upload_id, file__owner=request.user)
    upload.expire_if_due()
    return upload


@api_view(['GET'])
@atomic
def upload_status(request, upload_id):
    upload = locked_upload(request, upload_id)
    detail = {'received_bytes': upload.received_bytes}
    if 'disconnected_at' in request.query_params:
        instant = serializers.DateTimeField().run_validation(request.query_params['disconnected_at'])
        detail['client_disconnected_at'] = instant.isoformat()
    TransferEvent.objects.create(upload=upload, actor=request.user, event_type='status', detail=detail)
    return Response(snapshot(upload))


@api_view(['PUT'])
@atomic
def put_chunk(request, upload_id, index):
    upload = locked_upload(request, upload_id)
    if upload.status not in ('uploading', 'completed'):
        return conflict('会话已失效，请重新上传')
    if index >= upload.total_chunks:
        return Response({'detail': '分块越界'}, status=400)
    start = index * upload.chunk_size
    size = min(upload.chunk_size, upload.file.size - start)
    end = start + size - 1
    expected = f'bytes {start}-{end}/{upload.file.size}'
    if request.headers.get('Content-Range', expected) != expected:
        return Response({'detail': '偏移不匹配'}, status=400)
    if request.content_type != 'application/octet-stream':
        return Response({'detail': '需要原始二进制分块'}, status=415)
    data = request.read(size + 1)
    if len(data) != size:
        return Response({'detail': '分块长度错误'}, status=400)
    digest = hashlib.sha256(data).hexdigest()
    previous = upload.chunks.filter(chunk_index=index).first()
    event = dict(upload=upload, actor=request.user, chunk_index=index,
                 offset_start=start, offset_end=end, bytes=size)
    if previous:
        if previous.sha256 != digest:
            TransferEvent.objects.create(**event, event_type='conflict')
            return conflict('已确认块内容不匹配')
    else:
        if upload.status != 'uploading':
            return conflict('会话已完成')
        directory = upload.file.directory
        directory.mkdir(parents=True, exist_ok=True)
        tmp = directory / f'{index}.tmp'
        tmp.write_bytes(data)
        tmp.replace(directory / str(index))
        UploadChunk.objects.create(upload=upload, chunk_index=index, offset_start=start,
                                   size_bytes=size, sha256=digest)
        upload.received_bytes += size
        upload.save()
    TransferEvent.objects.create(**event, event_type='duplicate' if previous else 'confirmed',
                                 detail={'received_bytes': upload.received_bytes, 'new_bytes': 0 if previous else size})
    return Response({'index': index, 'received_bytes': upload.received_bytes, 'duplicate': bool(previous)})


def merge(directory, chunks):
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with (directory / 'merging').open('wb') as output:
        for chunk in chunks:
            part = hashlib.sha256()
            with (directory / str(chunk.chunk_index)).open('rb') as source:
                while data := source.read(BLOCK):
                    digest.update(data)
                    part.update(data)
                    output.write(data)
            if part.hexdigest() != chunk.sha256:
                return ''
    return digest.hexdigest()


@api_view(['POST'])
@atomic
def complete(request, upload_id):
    sender_hash = validated(Digest, request.data)['sha256'].lower()
    upload = locked_upload(request, upload_id)
    file = upload.file
    if upload.status == 'completed' and file.sender_sha256 == sender_hash:
        return Response(snapshot(upload))
    if upload.status != 'uploading':
        return conflict('上传已结束，不能更改')
    chunks = list(upload.chunks.order_by('chunk_index'))
    if len(chunks) != upload.total_chunks or upload.received_bytes != file.size:
        return conflict('缺少分块')
    upload.status = 'completing'
    upload.save()
    directory = file.directory
    file.sender_sha256 = sender_hash
    try:
        file.server_sha256 = merge(directory, chunks)
    except FileNotFoundError:
        file.server_sha256 = ''
    tmp = directory / 'merging'
    if file.server_sha256 != sender_hash:
        tmp.unlink(missing_ok=True)
        file.state = 'failed'
        upload.status = 'failed'
    else:
        tmp.replace(directory / 'content')
        file.state = 'ready'
        file.completed_at = timezone.now()
        upload.status = 'completed'
    file.save()
    upload.save()
    TransferEvent.objects.create(upload=upload, actor=request.user, event_type=upload.status,
                                 detail={'server_sha256': file.server_sha256, 'sender_sha256': sender_hash})
    # Keep retry inputs until the terminal state is durable, including on DB rollback.
    for part in chunks:
        path = directory / str(part.chunk_index)
        transaction.on_commit(lambda p=path: p.unlink(missing_ok=True), robust=True)
    if upload.status == 'failed':
        return conflict('分块损坏或文件校验失败，请重新上传')
    return Response(snapshot(upload))


def transfer_data(item):
    file = item.file
    return {
        'id': str(item.pk), 'file_id': str(file.pk), 'name': file.name, 'size': file.size,
        'folder': file.mime == 'application/vnd.luoxun.folder-v1',
        'sender_id': file.owner_id, 'sender_name': file.owner.username,
        'recipient_id': item.recipient_id, 'recipient_name': item.recipient.username,
        'server_sha256': file.server_sha256, 'sender_sha256': file.sender_sha256,
        'recipient_sha256': item.recipient_sha256, 'status': item.status,
        'created_at': item.created_at.isoformat(),
        'verified_at': item.verified_at.isoformat() if item.verified_at else None,
    }


def broadcast(item):
    notify([item.file.owner_id, item.recipient_id], 'transfer.updated', transfer_data(item))


@api_view(['GET', 'POST'])
@atomic
def transfers(request):
    if request.method == 'GET':
        items = Transfer.objects.select_related('file__owner', 'recipient').filter(
            Q(file__owner=request.user) | Q(recipient=request.user)).order_by('-created_at', '-pk')
        return Response({'items': [transfer_data(item) for item in items]})
    data = validated(NewTransfer, request.data)
    file = get_object_or_404(FileObject, pk=data['file_id'], owner=request.user, state='ready')
    recipient = get_object_or_404(get_user_model(), pk=data['recipient_id'], is_active=True)
    if request.user == recipient:
        return Response({'detail': '不能发送给自己'}, status=400)
    item, created = Transfer.objects.get_or_create(file=file, recipient=recipient)
    if created:
        TransferEvent.objects.create(transfer=item, actor=request.user, event_type='created')
        broadcast(item)
    return Response(transfer_data(item), status=201 if created else 200)


def byte_range(header, size):
    match = re.fullmatch(r'bytes=([0-9]{0,19})-([0-9]{0,19})', header)
    if not match or not size:
        return None
    left, right = match.groups()
    if left:
        start = int(left)
        end = min(int(right), size - 1) if right else size - 1
    elif right:
        start, end = max(0, size - int(right)), size - 1
    else:
        return None
    return (start, end) if start <= end else None


def blocks(path, start, length):
    with path.open('rb') as stream:
        stream.seek(start)
        while length:
            data = stream.read(min(BLOCK, length))
            if not data:
                raise OSError('文件被截断')
            yield data
            length -= len(data)


async def async_blocks(iterator):
    # Django buffers the entire sync iterator under ASGI. Pull one block per await instead.
    try:
        while block := await sync_to_async(next)(iterator, None):
            yield block
    finally:
        iterator.close()


@api_view(['GET'])
@atomic
def content(request, file_id):
    item = get_object_or_404(Transfer.objects.select_for_update().select_related('file'),
                             file_id=file_id, recipient=request.user, file__state='ready')
    return stream_file(request, item.file, item.file.name, item)


def stream_file(request, file, name, item=None, inline=False):
    etag = f'"{file.server_sha256}"'
    header = request.headers.get('Range') if request.headers.get('If-Range', etag) == etag else None
    bounds = byte_range(header, file.size) if header is not None else (0, file.size - 1)
    if bounds is None:
        return Response(status=416, headers={'Content-Range': f'bytes */{file.size}'})
    start, end = bounds
    length = end - start + 1
    path = file.directory / 'content'
    if not path.is_file() or path.stat().st_size != file.size:
        return conflict('服务端文件缺失或长度异常')
    if item and item.status in ('created', 'failed'):
        item.status = 'downloading'
        item.recipient_sha256 = ''
        item.verified_at = None
        item.save()
        broadcast(item)
    if item:
        TransferEvent.objects.create(transfer=item, actor=request.user, event_type='download_requested',
                                     offset_start=start, offset_end=end if length else None, bytes=length)
    stream = blocks(path, start, length)
    response = StreamingHttpResponse(async_blocks(stream) if hasattr(request, 'scope') else stream,
                                     content_type='application/octet-stream', status=206 if header else 200)
    response['Accept-Ranges'] = 'bytes'
    response['Content-Length'] = length
    response['ETag'] = etag
    response['Content-Disposition'] = content_disposition_header(not inline, name)
    response['Cache-Control'] = 'private, no-store, no-transform'
    if header:
        response['Content-Range'] = f'bytes {start}-{end}/{file.size}'
    return response


@api_view(['POST'])
@atomic
def verification(request, transfer_id):
    digest = validated(Digest, request.data)['sha256'].lower()
    item = get_object_or_404(Transfer.objects.select_for_update().select_related('file'),
                             pk=transfer_id, recipient=request.user, file__state='ready')
    if item.recipient_sha256 == digest:
        return Response(transfer_data(item))
    if item.status != 'downloading':
        return conflict('请先下载或检查校验状态')
    item.recipient_sha256 = digest
    item.verified_at = timezone.now()
    item.status = 'completed' if digest == item.file.server_sha256 == item.file.sender_sha256 else 'failed'
    item.save()
    TransferEvent.objects.create(transfer=item, actor=request.user, event_type=item.status,
                                 detail={'recipient_sha256': digest})
    broadcast(item)
    return Response(transfer_data(item))
