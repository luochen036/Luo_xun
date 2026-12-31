from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from files.models import Transfer
from .models import Conversation, Message


API = '/api/v1/'


class ChatTests(TestCase):
    def setUp(self):
        self.a, self.b, self.c, self.d = [User.objects.create(username=n) for n in 'abcd']
        self.client = APIClient()
        self.client.force_authenticate(self.a)

    def post(self, path, status=201, **data):
        r = self.client.post(API + path, data, format='json')
        self.assertEqual(r.status_code, status, r.data)
        return r.data

    def connect(self, user):
        invitation = self.post('friends/requests', to_user_id=user.pk)
        self.client.force_authenticate(user)
        self.post(f"friends/requests/{invitation['id']}/accept", 200)
        self.client.force_authenticate(self.a)

    def test_requests_and_direct(self):
        self.assertEqual(self.client.get(API + 'users?q=b').data, [{'id': self.b.pk, 'username': 'b'}])
        self.post('friends/requests', 400, to_user_id=self.a.pk)
        self.post('conversations', 400, type='direct', member_ids=[self.b.pk])
        for action in ['cancel', 'reject']:
            pk = self.post('friends/requests', to_user_id=self.b.pk)['id']
            self.post(f'friends/requests/{pk}/accept', 404)
            self.client.force_authenticate(self.b)
            self.post('friends/requests', 400, to_user_id=self.a.pk)
            self.client.force_authenticate(self.a if action == 'cancel' else self.b)
            self.post(f'friends/requests/{pk}/{action}', 200)
            self.client.force_authenticate(self.a)
        self.connect(self.b)
        self.post('friends/requests', 400, to_user_id=self.b.pk)
        chat = self.post('conversations', type='direct', member_ids=[self.b.pk])
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(API + 'friends').data, [{'id': self.a.pk, 'username': 'a', 'status': 'offline', 'text': ''}])
        other = self.post('conversations', 200, type='direct', member_ids=[self.a.pk])
        self.assertEqual(chat['id'], other['id'])
        self.assertEqual(other['name'], 'a')

    def test_group_history_access_pagination_and_retry(self):
        for user in [self.b, self.c, self.d]:
            self.connect(user)
        self.post('conversations', 400, type='group', name='试验', member_ids=[self.b.pk] * 2)
        chat = self.post('conversations', type='group', name='试验', member_ids=[self.b.pk, self.c.pk])
        base = f"conversations/{chat['id']}/"
        path = base + 'messages'
        token = str(uuid4())
        with patch('chat.views.notify') as notify:
            first = self.post(path, client_msg_id=token, content='实验 01 🧪')
            self.assertEqual(self.post(path, 200, client_msg_id=token, content=first['content']), first)
            self.post(path, 409, client_msg_id=token, content='另一条')
            notify.assert_called_once()
            recipients, kind, payload = notify.call_args.args
            self.assertCountEqual(recipients, [self.a.pk, self.b.pk, self.c.pk])
            self.assertEqual((kind, payload), ('message.created', first))
        self.client.force_authenticate(self.b)
        self.post(base + 'members', 404, member_ids=[self.d.pk])
        for i in range(2, 5):
            self.post(path, client_msg_id=str(uuid4()), content=str(i))
        self.client.force_authenticate(self.c)
        for cursor, expected in [('after_seq=1', [2, 3]), ('before_seq=4', [3, 2]), ('', [4, 3])]:
            page = self.client.get(API + path + '?limit=2&' + cursor).data
            self.assertTrue(page['has_more'])
            self.assertEqual([m['seq'] for m in page['items']], expected)
            self.assertEqual(page['next_cursor'], expected[-1])
        self.client.force_authenticate(self.d)
        self.assertEqual(self.client.get(API + path).status_code, 404)
        self.post(path, 403, client_msg_id=str(uuid4()), content='不可见')
        self.client.force_authenticate(self.a)
        self.post(base + 'members', 200, member_ids=[self.d.pk])
        self.client.force_authenticate(self.d)
        self.assertEqual(self.client.get(API + path + '?after_seq=0').data['items'][0], first)


class AttachmentMessageTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(self.settings(MEDIA_ROOT=Path(directory.name)))
        self.a, self.b, self.c, self.d = [User.objects.create(username=n) for n in 'abcd']
        self.chat = Conversation.objects.create(type='group', owner=self.a, name='附件')
        self.chat.members.add(self.a, self.b, self.c)
        self.client = APIClient()
        self.client.force_authenticate(self.a)

    def upload(self, content, name='照片.png', mime='image/png'):
        started = self.client.post(API + 'files/uploads', {'name': name, 'size': len(content), 'mime': mime}, format='json')
        self.assertEqual(started.status_code, 201, started.data)
        upload_id = started.data['upload_id']
        put = self.client.put(API + f'files/uploads/{upload_id}/chunks/0', content,
                              content_type='application/octet-stream',
                              HTTP_CONTENT_RANGE=f'bytes 0-{len(content) - 1}/{len(content)}')
        self.assertEqual(put.status_code, 200, put.data)
        done = self.client.post(API + f'files/uploads/{upload_id}/complete',
                                {'sha256': sha256(content).hexdigest()}, format='json')
        self.assertEqual(done.status_code, 200, done.data)
        return started.data['file_id']

    def test_attachment_history_preview_download_and_permissions(self):
        image = b'\x89PNG\r\n\x1a\n' + b'attachment-test'
        file_id = self.upload(image)
        path = API + f'conversations/{self.chat.pk}/messages'
        token = str(uuid4())
        body = {'client_msg_id': token, 'file_id': file_id, 'content': '实验照片'}

        first = self.client.post(path, body, format='json')
        self.assertEqual(first.status_code, 201, first.data)
        self.assertTrue(first.data['attachment']['image'])
        self.assertEqual(first.data['attachment']['name'], '照片.png')
        self.assertEqual(self.client.post(path, body, format='json').data, first.data)
        self.assertEqual(self.client.post(path, {**body, 'content': '改过的说明'}, format='json').status_code, 409)
        self.assertEqual(Transfer.objects.filter(file_id=file_id).count(), 2)
        self.assertEqual(self.client.post(path, {'client_msg_id': str(uuid4()), 'content': '   '}, format='json').status_code, 400)

        message_id = first.data['id']
        self.client.force_authenticate(self.b)
        history = self.client.get(path).data['items']
        self.assertEqual(history[0]['attachment']['mime'], 'image/png')
        preview = self.client.get(API + f'messages/{message_id}/attachment')
        self.assertEqual(preview.status_code, 200)
        self.assertIn('inline', preview['Content-Disposition'])
        self.assertEqual(b''.join(preview.streaming_content), image)
        transfer = self.client.get(API + f'messages/{message_id}/transfer')
        self.assertEqual(transfer.status_code, 200, transfer.data)
        self.assertEqual(transfer.data['recipient_id'], self.b.pk)
        downloaded = self.client.get(API + f'files/{file_id}/content')
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(b''.join(downloaded.streaming_content), image)

        self.client.force_authenticate(self.d)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/attachment').status_code, 404)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/transfer').status_code, 404)

        self.chat.members.add(self.d)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/attachment').status_code, 200)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/transfer').status_code, 200)
        self.assertEqual(Transfer.objects.filter(file_id=file_id).count(), 3)

        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/transfer').status_code, 400)
        self.assertEqual(self.client.get(API + f'messages/{message_id}/attachment').status_code, 200)


class ParallelSendTests(TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    @patch('chat.views.notify')
    def test_parallel_numbered_messages(self, notify):
        people = [User.objects.create(username=n) for n in 'abc']
        chat = Conversation.objects.create(type='group', owner=people[0], name='并发')
        chat.members.add(*people)
        start = Barrier(len(people))

        def worker(user):
            client = APIClient()
            client.force_authenticate(user)
            try:
                start.wait(timeout=10)
                for i in range(10):
                    body = {'content': f'{user.username}-{i}', 'client_msg_id': str(uuid4())}
                    for status in (201, 200):
                        r = client.post(API + f'conversations/{chat.pk}/messages', body, format='json')
                        self.assertEqual(r.status_code, status)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(worker, people))
        rows = Message.objects.order_by('seq')
        self.assertEqual(list(rows.values_list('seq', flat=True)), list(range(1, 31)))
        self.assertCountEqual(rows.values_list('content', flat=True), [f'{n}-{i}' for n in 'abc' for i in range(10)])
        self.assertEqual(notify.call_count, 30)
