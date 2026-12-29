from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from .models import FileObject, TransferEvent, UploadChunk, UploadSession
from .views import CHUNK_SIZE, MAX_SIZE, content

API = '/api/v1/'
UPLOADS = API + 'files/uploads'
TRANSFERS = API + 'transfers'
BINARY = 'application/octet-stream'


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


class FileTests(TransactionTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(self.settings(MEDIA_ROOT=Path(directory.name)))
        self.a, self.b, self.c = [get_user_model().objects.create(username=u) for u in 'abc']
        self.sender, self.receiver, self.other = map(client_for, (self.a, self.b, self.c))

    def start(self, size):
        response = self.sender.post(UPLOADS, {'name': '实验.bin', 'size': size}, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.upload = UPLOADS + '/' + data['upload_id']
        self.url = API + 'files/' + data['file_id'] + '/content'
        self.send_data = {'file_id': data['file_id'], 'recipient_id': self.b.pk}
        return data

    def finish(self, digest):
        result = self.sender.post(self.upload + '/complete', {'sha256': digest}, format='json')
        self.assertEqual(result.json()['server_sha256'], digest)
        response = self.sender.post(TRANSFERS, self.send_data, format='json')
        self.assertEqual(response.status_code, 201)
        self.verify = TRANSFERS + '/' + response.json()['id'] + '/verification'
        self.assertEqual(self.sender.post(TRANSFERS, self.send_data, format='json').json(), response.json())

    def test_100_mib_resume_retry_and_range_download(self):
        size = 100 * 1024**2
        status = self.start(size)
        self.assertEqual(status['total_chunks'], 25)
        sender_hash = sha256()
        for index in status['missing_indices']:
            data = bytes([index]) * CHUNK_SIZE
            sender_hash.update(data)
            url = self.upload + f'/chunks/{index}'
            response = self.sender.put(url, data, content_type=BINARY)
            self.assertEqual(response.json()['received_bytes'], (index + 1) * CHUNK_SIZE)
            if index == 11:
                status = self.sender.get(self.upload, {'disconnected_at': timezone.now().isoformat()}).json()
                self.assertEqual(status['missing_indices'], list(range(12, 25)))
                retry = self.sender.put(url, data, content_type=BINARY)
                self.assertEqual(retry.json(), {'duplicate': True, 'received_bytes': 12 * CHUNK_SIZE, 'index': 11})
        resume = TransferEvent.objects.get(event_type='status')
        self.assertIn('client_disconnected_at', resume.detail)
        events = TransferEvent.objects.filter(pk__gt=resume.pk).order_by('pk')
        self.assertEqual(events[0].event_type, 'duplicate')
        self.assertEqual(events[1].offset_start, 12 * CHUNK_SIZE)
        self.assertEqual(sum(event.detail['new_bytes'] for event in events), 13 * CHUNK_SIZE)
        self.finish(sender_hash.hexdigest())
        self.assertFalse((FileObject.objects.get().directory / '0').exists())
        receiver_hash = sha256()
        for header, expected in [('bytes=0-999', '0-999'), ('bytes=1000-', f'1000-{size - 1}')]:
            response = self.receiver.get(self.url, HTTP_RANGE=header)
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response['Content-Range'], f'bytes {expected}/{size}')
            self.assertEqual(response['ETag'], f'"{sender_hash.hexdigest()}"')
            for block in response.streaming_content:
                receiver_hash.update(block)
        verified = self.receiver.post(self.verify, {'sha256': receiver_hash.hexdigest()}, format='json').json()
        self.assertEqual(verified['status'], 'completed')
        self.assertEqual(verified['recipient_sha256'], sender_hash.hexdigest())

    def test_access_and_verification(self):
        self.start(3)
        chunk = self.upload + '/chunks/0'
        ok = {'sha256': sha256(b'abc').hexdigest()}
        bad = {'sha256': '0' * 64}
        self.assertEqual(self.other.get(self.upload).status_code, 404)
        self.assertEqual(self.other.put(chunk, b'abc', content_type=BINARY).status_code, 404)
        self.assertEqual(self.other.post(self.upload + '/complete', ok, format='json').status_code, 404)
        self.assertEqual(self.sender.post(TRANSFERS, self.send_data, format='json').status_code, 404)
        self.assertEqual(self.sender.post(self.upload + '/complete', ok, format='json').status_code, 409)
        self.assertEqual(self.sender.put(chunk, b'ab', content_type=BINARY).status_code, 400)
        self.assertEqual(self.sender.put(chunk, b'abc', content_type=BINARY, HTTP_CONTENT_RANGE='bytes 1-3/3').status_code, 400)
        self.sender.put(chunk, b'abc', content_type=BINARY, HTTP_CONTENT_RANGE='bytes 0-2/3')
        self.assertEqual(self.sender.put(chunk, b'xyz', content_type=BINARY).status_code, 409)
        self.finish(ok['sha256'])
        self.assertEqual(self.other.post(TRANSFERS, self.send_data, format='json').status_code, 404)
        self.assertEqual(self.other.get(TRANSFERS).json()['items'], [])
        self.assertEqual(self.other.get(self.url).status_code, 404)
        self.assertEqual(self.sender.get(self.url).status_code, 404)
        self.assertEqual(self.receiver.post(self.verify, ok, format='json').status_code, 409)
        for header in ['bytes=-0', 'bytes=3-', 'bytes=2-1', 'bytes=0-1,2-3', 'bytes=-']:
            response = self.receiver.get(self.url, HTTP_RANGE=header)
            self.assertEqual(response.status_code, 416)
            self.assertEqual(response['Content-Range'], 'bytes */3')
        self.assertEqual(b''.join(self.receiver.get(self.url, HTTP_RANGE='bytes=-2').streaming_content), b'bc')
        self.assertEqual(self.sender.post(self.verify, ok, format='json').status_code, 404)
        self.assertEqual(self.receiver.post(self.verify, bad, format='json').json()['status'], 'failed')
        retry = self.receiver.get(self.url, HTTP_RANGE='bytes=1-', HTTP_IF_RANGE='"stale"')
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(b''.join(retry.streaming_content), b'abc')
        self.assertEqual(self.receiver.post(self.verify, ok, format='json').json()['status'], 'completed')
        self.assertEqual(self.receiver.post(self.verify, bad, format='json').status_code, 409)

    def test_validation_and_failure(self):
        for name, size, code in [('../abc', 1, 400), ('a\\b', 1, 400), ('a', -1, 400), ('a', MAX_SIZE + 1, 413)]:
            self.assertEqual(self.sender.post(UPLOADS, {'name': name, 'size': size}, format='json').status_code, code)
        self.start(1)
        self.assertEqual(self.sender.put(self.upload + '/chunks/1', b'x', content_type=BINARY).status_code, 400)
        self.sender.put(self.upload + '/chunks/0', b'x', content_type=BINARY)
        response = self.sender.post(self.upload + '/complete', {'sha256': '0' * 64}, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.sender.get(self.upload).json()['status'], 'failed')
        self.assertEqual(self.sender.post(TRANSFERS, self.send_data, format='json').status_code, 404)
        self.start(1)
        UploadSession.objects.filter(status='uploading').update(expires_at=timezone.now())
        self.assertEqual(self.sender.get(self.upload).json()['status'], 'expired')

    def test_expiry_keeps_evidence_and_ready_files(self):
        self.start(1)
        self.sender.put(self.upload + '/chunks/0', b'x', content_type=BINARY)
        self.finish(sha256(b'x').hexdigest())
        ready_url = self.url
        stale = self.start(1)
        self.sender.put(self.upload + '/chunks/0', b'y', content_type=BINARY)
        UploadSession.objects.update(expires_at=timezone.now())
        call_command('expire_uploads')
        self.assertFalse(FileObject.objects.get(pk=stale['file_id']).directory.exists())
        self.assertEqual(UploadChunk.objects.count(), 2)
        self.assertEqual(b''.join(self.receiver.get(ready_url).streaming_content), b'x')

    def test_empty_file(self):
        self.start(0)
        self.finish(sha256().hexdigest())
        self.assertEqual(self.receiver.get(self.url, HTTP_RANGE='bytes=0-').status_code, 416)
        self.assertEqual(b''.join(self.receiver.get(self.url).streaming_content), b'')

    def test_space_download_checks_membership_on_every_range(self):
        space = API + 'spaces/' + self.sender.post(API + 'spaces', {'name':'实验组'}).json()['id']
        url = space + '/resources'
        self.sender.post(space + '/members', {'username':'b'})
        self.receiver.post(space + '/accept')
        file = self.start(3)
        self.sender.put(self.upload + '/chunks/0', b'abc', content_type=BINARY)
        data = {'file_id':file['file_id']}
        self.assertEqual(self.sender.post(url, data).status_code, 404)
        self.sender.post(self.upload + '/complete', {'sha256':sha256(b'abc').hexdigest()})
        self.assertEqual(self.receiver.post(url, data).status_code, 404)
        entry = self.sender.post(url, data, format='json').json()
        self.assertEqual(self.sender.post(url, data, format='json').json(), entry)
        other = self.start(0)
        self.sender.post(self.upload + '/complete', {'sha256':sha256().hexdigest()})
        copy = self.sender.post(url, {'file_id':other['file_id']}, format='json').json()
        self.assertEqual(copy['name'], '实验 (2).bin')
        path = url + '/' + entry['id']
        download = path + '/content'
        self.assertEqual(self.other.get(download).status_code, 404)
        self.assertEqual(b''.join(self.receiver.get(download, HTTP_RANGE='bytes=1-').streaming_content), b'bc')
        self.assertEqual(self.receiver.get(API + 'files/' + file['file_id'] + '/content').status_code, 404)
        self.sender.delete(space + '/members/' + str(self.b.pk))
        self.assertEqual(self.receiver.get(download, HTTP_RANGE='bytes=0-').status_code, 404)
        self.assertEqual(self.sender.delete(path, entry, format='json').status_code, 204)
        self.assertEqual(self.sender.get(download).status_code, 404)

    def test_parallel_chunk_and_complete(self):
        self.start(3)
        barrier = Barrier(2, timeout=10)

        def call(action):
            try:
                client = client_for(self.a)
                barrier.wait()
                if action == 'chunk':
                    return client.put(self.upload + '/chunks/0', b'abc', content_type=BINARY).json()
                data = {'sha256': sha256(b'abc').hexdigest()}
                return client.post(self.upload + '/complete', data, format='json').json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(call, ['chunk'] * 2))
            self.assertCountEqual([r['duplicate'] for r in responses], [True, False])
            self.assertEqual(UploadChunk.objects.count(), 1)
            first, retry = pool.map(call, ['complete'] * 2)
            self.assertEqual(first['status'], 'completed')
            self.assertEqual(first, retry)
            self.assertEqual(TransferEvent.objects.filter(event_type='completed').count(), 1)

    def test_asgi_stream(self):
        self.start(3)
        self.sender.put(self.upload + '/chunks/0', b'abc', content_type=BINARY)
        self.finish(sha256(b'abc').hexdigest())
        request = APIRequestFactory().get(self.url)
        request.scope = {'type': 'http'}
        force_authenticate(request, self.b)
        response = content(request, file_id=self.send_data['file_id'])
        self.assertTrue(response.is_async)

        async def consume():
            return [block async for block in response.streaming_content]

        self.assertEqual(async_to_sync(consume)(), [b'abc'])
