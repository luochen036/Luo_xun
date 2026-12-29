from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Login
from . import monitoring
from .models import OpsAudit, SystemSetting

API = '/api/v1/'


class AdminTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(username='root_admin', password='admin-pass-123', is_staff=True, is_superuser=True)
        self.user = User.objects.create_user(username='normal_user', password='user-pass-123')
        self.anon = APIClient()
        self.client, self.member = APIClient(), APIClient()
        for client, username, password in ((self.client, 'root_admin', 'admin-pass-123'),
                                           (self.member, 'normal_user', 'user-pass-123')):
            token = client.post(API + 'auth/login', {'username': username, 'password': password},
                                format='json', HTTP_X_LX_CLIENT='desktop').json()['access']
            client.credentials(HTTP_AUTHORIZATION='Bearer ' + token)
        monitoring.requests.reset()

    def test_admin_endpoints_require_staff_and_public_config_is_open(self):
        config = self.anon.get(API + 'config')
        self.assertEqual(config.status_code, 200)
        self.assertEqual(config.json(), {'site_name': '洛讯', 'announcement': '', 'registration_enabled': True, 'max_upload_mb': 512})
        for route in ('admin/overview', 'admin/settings', 'admin/audit'):
            self.assertEqual(self.anon.get(API + route).status_code, 401)
            self.assertEqual(self.member.get(API + route).status_code, 403)
        self.assertEqual(self.anon.post(API + 'admin/ticket').status_code, 401)
        self.assertEqual(self.member.post(API + 'admin/ticket').status_code, 403)
        self.assertEqual(self.client.post(API + 'admin/ticket').status_code, 200)
        self.assertEqual(self.member.get(API + 'admin/settings').status_code, 403)
        self.assertEqual(self.member.put(API + 'admin/settings', {'site_name': 'hack'}, format='json').status_code, 403)
        self.assertEqual(self.member.get(API + 'users/me').data['role'], 'user')
        self.assertEqual(self.client.get(API + 'users/me').data['role'], 'admin')

    def test_overview_contains_real_metrics_and_history(self):
        monitoring._HISTORY.clear()
        self.anon.get(API + 'config')
        result = self.client.get(API + 'admin/overview')
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertTrue(data['database']['ok'])
        self.assertIn('cpu_percent', data['system'])
        self.assertTrue(0 <= data['system']['cpu_percent'] <= 100)
        self.assertTrue(0 <= data['system']['memory_percent'] <= 100)
        self.assertGreaterEqual(data['counts']['users'], 2)
        self.assertIn('online_users', data['online'])
        self.assertIn('ws_connections', data['online'])
        self.assertIn('python', data['app'])
        self.assertIn('commit', data['app'])
        self.assertTrue(len(data['history']) >= 1)
        self.assertGreaterEqual(data['requests']['total'], 1)
        self.assertIn('latency_ms', data['database'])

    def test_settings_validation_audit_broadcast_and_real_effects(self):
        with patch('config.events.notify_all') as push:
            result = self.client.put(API + 'admin/settings', {
                'site_name': '洛讯实验室', 'announcement': '今晚维护', 'registration_enabled': False, 'max_upload_mb': 1,
            }, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        push.assert_called_once()
        self.assertEqual(push.call_args.args[0], 'config.changed')
        self.assertEqual(push.call_args.args[1]['registration_enabled'], False)
        self.assertEqual(OpsAudit.objects.filter(action='settings.update').count(), 1)
        self.assertEqual(SystemSetting.objects.count(), 4)
        self.assertEqual(self.anon.get(API + 'config').json()['site_name'], '洛讯实验室')
        self.assertIn('今晚维护', self.anon.get(API + 'config').json()['announcement'])
        with patch('config.events.notify_all') as push:
            unchanged = self.client.put(API + 'admin/settings', {'site_name': '洛讯实验室'}, format='json')
        self.assertEqual(unchanged.status_code, 200)
        push.assert_not_called()
        self.assertEqual(unchanged.json()['changed'], {})
        self.assertEqual(unchanged.json()['settings']['site_name'], '洛讯实验室')
        self.assertEqual(unchanged.json()['audit'][0]['actor'], 'root_admin')
        # Public registration is blocked while login/upload limits stay enforced.
        blocked = self.anon.post(API + 'auth/register', {'username': 'new_user', 'password': 'new-pass-123'}, format='json',
                                 HTTP_X_LX_CLIENT='desktop')
        self.assertEqual(blocked.status_code, 403)
        self.assertIn('未开放', blocked.json()['detail'])
        reply = self.client.post(API + 'files/uploads', {'name': 'a.bin', 'size': 2 * 1024 ** 2}, format='json')
        self.assertEqual(reply.status_code, 413)
        self.assertIn('1 MiB', reply.json()['detail'])
        ok = self.client.post(API + 'files/uploads', {'name': 'a.bin', 'size': 1024 ** 2}, format='json')
        self.assertEqual(ok.status_code, 201)
        with patch('config.events.notify_all'):
            self.client.put(API + 'admin/settings', {'registration_enabled': True, 'max_upload_mb': 512}, format='json')
        allowed = self.anon.post(API + 'auth/register', {'username': 'new_user', 'password': 'new-pass-123'}, format='json',
                                 HTTP_X_LX_CLIENT='desktop')
        self.assertEqual(allowed.status_code, 200)
        for bad in ({'site_name': ''}, {'site_name': 'x' * 31}, {'announcement': 'x' * 301}, {'registration_enabled': 'yes'},
                    {'max_upload_mb': 0}, {'max_upload_mb': 513}, {'max_upload_mb': True}, {'unknown': 1}, {}):
            self.assertEqual(self.client.put(API + 'admin/settings', bad, format='json').status_code, 400, bad)

    def test_set_admin_command_create_promote_and_revoke(self):
        call_command('set_admin', 'normal_user', stdout=StringIO())
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_staff and self.user.is_superuser)
        call_command('set_admin', 'normal_user', '--revoke', stdout=StringIO())
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff or self.user.is_superuser)
        with patch.dict('os.environ', {'LX_ADMIN_PASSWORD': 'another-pass-123'}):
            call_command('set_admin', 'new_admin', '--create', stdout=StringIO())
        created = get_user_model().objects.get(username='new_admin')
        self.assertTrue(created.is_staff and created.check_password('another-pass-123'))
