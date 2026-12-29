from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from secrets import token_urlsafe
import json
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase

from config.asgi import application
from chat.models import Friendship
from . import presence


class SessionTests(TransactionTestCase):
    def setUp(self):
        self.desktop = APIClient(HTTP_X_LX_CLIENT='desktop')
        self.web = APIClient(HTTP_X_LX_CLIENT='web', HTTP_ORIGIN='https://testserver')
        self.credentials = {'username': '实验组', 'password': token_urlsafe(18)}
        self.auth = self.desktop.post('/api/v1/auth/register', self.credentials, format='json').json()
        self.desktop.credentials(HTTP_AUTHORIZATION='Bearer '+self.auth['access'])

    def test_web_refresh_and_device_logout(self):
        url = '/api/v1/auth/token/refresh'
        session = self.web.post('/api/v1/auth/login', self.credentials, secure=True, format='json')
        self.assertNotIn('refresh', session.json())
        self.assertTrue(session.cookies['lx_refresh']['httponly'])
        self.assertTrue(session.cookies['lx_refresh']['secure'])
        self.assertEqual(self.web.post(url, secure=True, HTTP_ORIGIN='https://other.invalid').status_code, 403)
        self.assertEqual(self.desktop.post('/api/v1/auth/logout').status_code, 204)
        self.assertEqual(self.desktop.get('/api/v1/users/me').status_code, 401)
        self.assertEqual(self.desktop.post(url, {'refresh': self.auth['refresh']}).status_code, 401)
        self.assertEqual(self.web.post(url, secure=True).status_code, 200)

    def test_ticket(self):
        data = self.desktop.post('/api/v1/realtime/ticket').json()
        async_to_sync(self.handshake)(data, 'websocket.send')
        async_to_sync(self.handshake)(data, 'websocket.close')

    async def handshake(self, data, expected):
        client = ApplicationCommunicator(application, {'type':'websocket', 'path':'/ws/realtime'})
        await client.send_input({'type':'websocket.connect'})
        self.assertEqual((await client.receive_output())['type'], 'websocket.accept')
        await client.send_input({'type':'websocket.receive', 'text':json.dumps(data)})
        self.assertEqual((await client.receive_output())['type'], expected)
        await client.send_input({'type':'websocket.disconnect','code':1000})
        await client.wait()


class PresenceTests(TestCase):
    def setUp(self):
        presence.reset()
        self.a, self.b, self.c = [User.objects.create(username=x) for x in ('alice', 'bob', 'carol')]
        Friendship.objects.create(user_low=self.a, user_high=self.b)
        self.a_client, self.b_client, self.c_client = APIClient(), APIClient(), APIClient()
        for client, user in ((self.a_client, self.a), (self.b_client, self.b), (self.c_client, self.c)):
            client.force_authenticate(user)
        self.addCleanup(presence.reset)

    def test_custom_offline_online_friend_visibility_and_connection_refcount(self):
        url = '/api/v1/presence/status'
        with patch('config.events.notify') as push:
            result = self.a_client.post(url, {'status': 'custom', 'text': ' 实验中 '}, format='json')
            self.assertEqual(result.data, {'status': 'custom', 'text': '实验中',
                                           'effective': {'status': 'offline', 'text': ''}})
            push.assert_called_once_with([self.a.pk, self.b.pk], 'presence.changed',
                                         {'user_id': self.a.pk, 'status': 'offline', 'text': ''})
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['status'], 'offline')
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['text'], '')
        with patch('config.events.notify') as push:
            presence.enter(self.a.pk, 'connection-1')
            push.assert_called_once_with([self.a.pk, self.b.pk], 'presence.changed',
                                         {'user_id': self.a.pk, 'status': 'custom', 'text': '实验中'})
        presence.enter(self.a.pk, 'connection-2')
        with patch('config.events.notify') as push:
            presence.leave(self.a.pk, 'connection-1')
            push.assert_not_called()
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['status'], 'custom')
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['text'], '实验中')
        with patch('config.events.notify') as push:
            result = self.a_client.post(url, {'status': 'offline'}, format='json')
            self.assertEqual(result.data['effective'], {'status': 'offline', 'text': ''})
            push.assert_called_once()
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['status'], 'offline')
        with patch('config.events.notify'):
            result = self.a_client.post(url, {'status': 'online'}, format='json')
            self.assertEqual(result.data['effective'], {'status': 'online', 'text': ''})
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['status'], 'online')
        with patch('config.events.notify') as push:
            presence.leave(self.a.pk, 'connection-2')
            push.assert_called_once_with([self.a.pk, self.b.pk], 'presence.changed',
                                         {'user_id': self.a.pk, 'status': 'offline', 'text': ''})
        self.assertEqual(self.b_client.get('/api/v1/friends').data[0]['status'], 'offline')
        self.assertEqual(self.c_client.get('/api/v1/friends').data, [])
        self.assertEqual(self.b_client.get('/api/v1/users/me').data['status'], 'online')

    def test_presence_validation(self):
        url = '/api/v1/presence/status'
        for payload in ({'status': 'away'}, {'status': 'custom'}, {'status': 'custom', 'text': '   '},
                        {'status': 'custom', 'text': 'x' * 31}, {'status': 'custom', 'text': 'bad\nline'},
                        {'status': 'custom', 'text': 12}):
            self.assertEqual(self.a_client.post(url, payload, format='json').status_code, 400)
        result = self.a_client.post(url, {'status': 'online', 'text': 'ignored'}, format='json')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data['text'], '')
