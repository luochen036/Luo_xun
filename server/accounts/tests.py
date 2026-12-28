from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from secrets import token_urlsafe
import json

from config.asgi import application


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
