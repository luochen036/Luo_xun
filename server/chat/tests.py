from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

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
