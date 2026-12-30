from concurrent.futures import ThreadPoolExecutor
import base64
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connections
from django.test import skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from .models import Presence, SheetRevision


def write_cell(value, row=1, col=1):
    return {'type': 'set_cell', 'row_id': row, 'col_id': col, 'value': value}


class Setup:
    def setUp(self):
        self.a, self.b, self.c = [User.objects.create(username=x) for x in ('alice', 'bob', 'carol')]
        self.client.force_authenticate(self.a)
        self.spaces = '/api/v1/spaces'
        space_id = self.client.post(self.spaces, {'name': '信号实验'}, format='json').data['id']
        self.space = f'{self.spaces}/{space_id}'
        sheet_id = self.client.post(self.space + '/sheets', {'title': '测试'}, format='json').data['id']
        self.sheet = f'/api/v1/sheets/{sheet_id}'

    def invite(self, user, accept=True):
        self.client.force_authenticate(self.a)
        result = self.client.post(self.space + '/members', {'username': user.username}, format='json')
        self.assertEqual(result.status_code, 204)
        self.client.force_authenticate(user)
        if accept:
            self.assertEqual(self.client.post(self.space + '/accept').status_code, 204)

    def submit(self, *ops, op_id=None):
        return self.client.post(self.sheet + '/operations', {'op_id': op_id or str(uuid4()), 'ops': ops}, format='json')


class Sheets(Setup, APITestCase):
    def test_sheet_creator_delete(self):
        self.invite(self.b)
        self.assertEqual(self.client.delete(self.sheet).status_code, 403)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.delete(self.sheet).status_code, 204)
        self.assertEqual(self.client.get(self.sheet).status_code, 404)

    def test_library_tree_and_membership(self):
        url = self.space + '/resources'
        def directory(name, parent=None):
            return self.client.post(url, {'kind': 'directory', 'name': name, 'parent': parent}, format='json')
        with patch('collab.resources.notify') as push:
            top = directory('实验').json()
            push.assert_called_once_with([self.a.pk], 'resources.changed', {'space_id': self.space.split('/')[-1]})
        self.assertEqual(directory('实验').status_code, 409)
        self.assertEqual(directory('../bad').status_code, 400)
        child = directory('子目录', top['id']).json()
        path = url + '/' + top['id']
        self.assertEqual(self.client.post(path, {**top, 'parent': child['id']}, format='json').status_code, 409)
        self.assertEqual(self.client.delete(path, top, format='json').status_code, 409)
        self.invite(self.b, False)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.post(self.space + '/accept')
        self.assertEqual(len(self.client.get(url).json()), 2)
        moved = url + '/' + child['id']
        self.assertEqual(self.client.post(moved, {**child, 'name':'归档', 'parent':None}, format='json').status_code, 204)
        self.assertEqual(self.client.delete(moved, child, format='json').status_code, 409)
        self.assertEqual(self.client.delete(path, top, format='json').status_code, 204)
        self.client.force_authenticate(self.c)
        self.assertEqual(directory('未授权').status_code, 404)

    def test_document_kinds_permissions_updates_and_readers(self):
        url = self.space + '/documents'
        for kind in ('rich', 'markdown', 'map'):
            self.assertEqual(self.client.post(url, {'title':'课程笔记', 'kind':kind}, format='json').status_code, 201)
        self.assertEqual(self.client.post(url, {'title':'错误', 'kind':'html'}, format='json').status_code, 400)
        self.assertEqual(len(self.client.get(self.spaces).json()['spaces'][0]['documents']), 3)
        doc = self.client.post(url, {'title':'协同文档', 'kind':'rich'}, format='json').json()
        endpoint = url + '/' + doc['id']
        update = base64.b64encode(b'valid-yjs-update').decode()
        op = {'op_id':str(uuid4()), 'data':update}
        with patch('collab.documents.notify') as push:
            first = self.client.post(endpoint, op, format='json')
            self.assertEqual(first.data, {'revision':1})
            push.assert_called_once_with([self.a.pk], 'document.changed', {'id':doc['id'], 'revision':1, 'epoch':1})
        self.assertEqual(self.client.post(endpoint, op, format='json').status_code, 200)
        self.assertEqual(self.client.post(endpoint, {**op, 'data':base64.b64encode(b'other-bytes').decode()}, format='json').status_code, 409)
        for data in ('***', 'YQ==', base64.b64encode(b'x'*(1024**2+1)).decode()):
            self.assertEqual(self.client.post(endpoint, {'op_id':str(uuid4()), 'data':data}, format='json').status_code, 400)
        self.assertEqual(self.client.get(endpoint + '?after=0').json()['items'][0]['revision'], 1)
        self.assertEqual(self.client.get(endpoint + '?after=1').json()['items'], [])
        self.assertEqual(self.client.get(endpoint + '?after=9').status_code, 400)
        self.invite(self.b)
        self.assertEqual(self.client.get(endpoint + '?after=0').json()['revision'], 1)
        self.assertEqual(self.client.post(endpoint, {**op, 'op_id':str(uuid4())}, format='json').status_code, 201)
        readers = self.client.post(endpoint + '/readers', {'connection_id':str(uuid4())}, format='json').data
        self.assertCountEqual(readers['names'], ['bob'])
        self.client.force_authenticate(self.c)
        self.assertEqual(self.client.post(url, {'title':'no', 'kind':'map'}, format='json').status_code, 404)
        self.assertEqual(self.client.get(endpoint).status_code, 404)
        self.assertEqual(self.client.post(endpoint, {'op_id':str(uuid4()), 'data':update}, format='json').status_code, 404)
        self.assertEqual(self.client.post(endpoint + '/readers', {'connection_id':str(uuid4())}, format='json').status_code, 404)
        self.client.force_authenticate(self.a)
        self.client.delete(self.space + '/members/' + str(self.b.pk))
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(endpoint).status_code, 404)
        self.assertEqual(self.client.post(endpoint + '/readers', {'connection_id':str(uuid4())}, format='json').status_code, 404)

    def test_invitation_is_not_membership_and_removal_revokes(self):
        self.invite(self.b, False)
        listed = self.client.get(self.spaces).data
        self.assertEqual(listed['spaces'], [])
        self.assertEqual(len(listed['invites']), 1)
        self.assertEqual(self.client.get(self.sheet).status_code, 404)
        self.assertEqual(self.client.post(self.space + '/sheets', {'title': 'no'}, format='json').status_code, 404)
        self.assertEqual(self.client.post(self.space + '/accept').status_code, 204)
        self.assertEqual(self.client.get(self.sheet).status_code, 200)
        self.assertEqual(self.client.post(self.space + '/members', {'username': 'carol'}, format='json').status_code, 404)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.delete(f'{self.space}/members/{self.a.id}').status_code, 409)
        self.assertEqual(self.client.delete(f'{self.space}/members/{self.b.id}').status_code, 204)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(self.sheet + '/revisions').status_code, 404)
        self.assertEqual(self.client.post(self.sheet + '/presence').status_code, 404)
        self.assertEqual(self.submit(write_cell('no')).status_code, 404)

    def test_lww_idempotency_and_cursor(self):
        op_id = str(uuid4())
        with patch('collab.views.notify') as push:
            first = self.submit(write_cell('初值'), op_id=op_id)
            retry = self.submit(write_cell('初值'), op_id=op_id)
            self.assertEqual(first.data, retry.data)
            push.assert_called_once_with([self.a.id], 'sheet.revised', first.data)
        self.assertEqual(self.submit(write_cell('other'), op_id=op_id).status_code, 409)
        self.invite(self.b)
        self.submit(write_cell('终值'), write_cell('保留', 2))
        self.assertEqual(self.client.get(self.sheet).data['cells'], {'1:1': '终值', '2:1': '保留'})
        self.submit({'type': 'clear_cell', 'row_id': 1, 'col_id': 1})
        self.assertEqual(self.client.get(self.sheet).data['cells'], {'2:1': '保留'})
        page = self.client.get(self.sheet + '/revisions?after_rev=1&limit=1').data
        self.assertTrue(page['has_more'])
        self.assertEqual(page['next_cursor'], 2)
        self.assertEqual(page['items'][0]['actor_id'], self.b.id)
        self.assertEqual(list(SheetRevision.objects.order_by('revision').values_list('revision', flat=True)), [1, 2, 3])

    def test_axis_order_tombstone_and_atomic_batch(self):
        insert = {'type': 'insert_row', 'after_id': 1}
        first = self.submit(insert).data['ops'][0]['id']
        second = self.submit(insert, {'type': 'insert_column'}, write_cell('a'), write_cell('b', 2, 2)).data
        self.assertEqual(self.client.get(self.sheet).data['rows'][:4], [1, second['ops'][0]['id'], first, 2])
        self.submit({'type': 'delete_row', 'row_id': 1}, {'type': 'delete_column', 'col_id': 2})
        result = self.submit(write_cell('rollback', 2, 1), write_cell('deleted'))
        self.assertEqual(result.status_code, 409)
        self.assertContains(result, 'TARGET_DELETED', status_code=409)
        self.assertEqual(self.submit(write_cell('gone', 2, 2)).status_code, 409)
        self.assertEqual(self.submit(write_cell('x', True, 1)).status_code, 400)
        state = self.client.get(self.sheet).data
        self.assertEqual((state['revision'], state['cells']), (3, {}))

    def test_multi_connection_expiry_and_revoke(self):
        def beat(key, leave=False):
            send = self.client.delete if leave else self.client.post
            return send(self.sheet + '/presence', {'connection_id': key}, format='json').data['users']

        keys = [str(uuid4()) for _ in range(4)]
        beat(keys[0])
        self.assertEqual(len(beat(keys[1])), 1)
        self.assertEqual(len(beat(keys[0], True)), 1)
        self.invite(self.b)
        beat(keys[2])
        self.invite(self.c)
        self.assertEqual(len(beat(keys[3])), 3)
        Presence.objects.filter(user=self.c).update(seen=timezone.now() - timedelta(minutes=1))
        self.client.force_authenticate(self.a)
        self.assertEqual(len(beat(keys[1])), 2)
        with patch('collab.views.notify') as push:
            self.client.delete(f'{self.space}/members/{self.b.id}')
            self.assertEqual(push.call_args_list[0].args[:2], ([self.a.id], 'sheet.presence.snapshot'))
        self.assertEqual(Presence.objects.count(), 1)

    def test_sheet_snapshot_and_restore(self):
        self.submit(write_cell('第一版', 1, 1))
        inserted = self.submit({'type': 'insert_row', 'after_id': 1}, write_cell('第二版', 2, 1)).data
        new_row = inserted['ops'][0]['id']
        self.submit(write_cell('第三版', 1, 1))
        first = self.client.get(self.sheet + '/snapshot?revision=1').data
        self.assertEqual((first['revision'], first['cells']), (1, {'1:1': '第一版'}))
        second = self.client.get(self.sheet + '/snapshot?revision=2').data
        self.assertIn(new_row, second['rows'])
        self.assertEqual(second['cells'], {'1:1': '第一版', '2:1': '第二版'})
        self.assertEqual(self.client.get(self.sheet + '/snapshot?revision=0').data['cells'], {})
        self.assertEqual(self.client.get(self.sheet + '/snapshot?revision=99').status_code, 400)
        op_id = str(uuid4())
        with patch('collab.views.notify') as push:
            result = self.client.post(self.sheet + '/restore', {'revision': 1, 'op_id': op_id}, format='json')
            self.assertEqual(result.status_code, 201)
            self.assertEqual(result.data['ops'], [{'type': 'restore', 'to_revision': 1}])
            push.assert_called_once()
        retry = self.client.post(self.sheet + '/restore', {'revision': 1, 'op_id': op_id}, format='json')
        self.assertEqual(retry.data['revision'], result.data['revision'])
        state = self.client.get(self.sheet).data
        self.assertEqual((state['revision'], state['cells']), (4, {'1:1': '第一版'}))
        self.assertNotIn(new_row, state['rows'])
        # Axis IDs are never reused, including after a restore.
        again = self.submit({'type': 'insert_row', 'after_id': 1}).data['ops'][0]['id']
        self.assertGreater(again, new_row)
        self.assertEqual(self.client.post(self.sheet + '/restore', {'revision': 5}, format='json').status_code, 400)
        self.assertEqual(self.client.post(self.sheet + '/restore', {'revision': 99}, format='json').status_code, 400)
        # A restore that follows another restore still replays to the requested state.
        self.submit(write_cell('恢复后', 1, 1))
        self.assertEqual(self.client.post(self.sheet + '/restore', {'revision': 2}, format='json').status_code, 201)
        state = self.client.get(self.sheet).data
        self.assertEqual(state['cells'], second['cells'])
        self.assertIn(new_row, state['rows'])
        self.client.force_authenticate(self.c)
        self.assertEqual(self.client.get(self.sheet + '/snapshot').status_code, 404)
        self.assertEqual(self.client.post(self.sheet + '/restore', {'revision': 1}, format='json').status_code, 404)

    def test_document_versions_restore_and_delete(self):
        url = self.space + '/documents'
        doc = self.client.post(url, {'title': '版本实验', 'kind': 'markdown'}, format='json').json()
        self.assertEqual(doc['created_by'], self.a.pk)
        endpoint = url + '/' + doc['id']

        def post(data):
            return self.client.post(endpoint, {'op_id': str(uuid4()),
                                               'data': base64.b64encode(data).decode()}, format='json')
        post(b'update-one')
        self.invite(self.b)
        post(b'update-two')
        versions = self.client.get(endpoint + '/versions').data
        self.assertEqual([v['revision'] for v in versions['items']], [1, 2])
        self.assertEqual(versions['items'][1]['actor'], 'bob')
        self.assertEqual(versions['epoch'], 1)
        self.assertEqual(self.client.get(endpoint + '/versions?after=9').status_code, 400)
        snapshot = base64.b64encode(b'full-state-snapshot').decode()
        result = self.client.post(endpoint + '/restore', {'revision': 1, 'data': snapshot}, format='json')
        self.assertEqual(result.status_code, 201)
        self.assertEqual((result.data['revision'], result.data['epoch']), (3, 2))
        current = self.client.get(endpoint + '?after=0').data
        self.assertEqual(current['epoch'], 2)
        self.assertEqual([i['revision'] for i in current['items']], [3])
        history = self.client.get(endpoint + '?after=0&epoch=1').data
        self.assertEqual([i['revision'] for i in history['items']], [1, 2])
        # Submissions carrying a stale epoch are refused until the client resyncs.
        stale = self.client.post(endpoint, {'op_id': str(uuid4()), 'epoch': 1,
                                            'data': base64.b64encode(b'late').decode()}, format='json')
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(post(b'update-three').status_code, 201)
        self.assertEqual(self.client.post(endpoint + '/restore', {'revision': 99, 'data': snapshot}, format='json').status_code, 400)
        self.assertEqual(self.client.post(endpoint + '/restore', {'revision': 1, 'data': '***'}, format='json').status_code, 400)
        # Only the creator may delete; members and strangers cannot.
        self.assertEqual(self.client.delete(endpoint).status_code, 403)
        self.client.force_authenticate(self.c)
        self.assertEqual(self.client.delete(endpoint).status_code, 404)
        self.client.force_authenticate(self.a)
        with patch('collab.documents.notify') as push:
            self.assertEqual(self.client.delete(endpoint).status_code, 204)
        self.assertIn('document.deleted', [c.args[1] for c in push.call_args_list])
        self.assertEqual(self.client.get(endpoint).status_code, 404)
        self.assertEqual(len(self.client.get(self.spaces).json()['spaces'][0]['documents']), 0)

    def test_legacy_document_delete_falls_back_to_owner(self):
        from .models import Document
        url = self.space + '/documents'
        doc = self.client.post(url, {'title': '旧文档', 'kind': 'rich'}, format='json').json()
        Document.objects.filter(pk=doc['id']).update(created_by=None)
        listed = self.client.get(self.spaces).json()['spaces'][0]['documents'][0]
        self.assertEqual(listed['created_by'], self.a.pk)
        self.invite(self.b)
        self.assertEqual(self.client.delete(url + '/' + doc['id']).status_code, 403)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.delete(url + '/' + doc['id']).status_code, 204)


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentEdits(Setup, APITransactionTestCase):
    def test_document_versions_in_autocommit(self):
        url = self.space + '/documents'
        doc = self.client.post(url, {'title': '历史', 'kind': 'rich'}, format='json').json()
        self.assertEqual(self.client.get(f"{url}/{doc['id']}/versions").status_code, 200)

    def test_three_overlapping_writes(self):
        self.invite(self.b)
        self.invite(self.c)
        gate = Barrier(3, timeout=10)

        def edit(user, row):
            try:
                client = APIClient()
                client.force_authenticate(user)
                gate.wait()
                ops = [write_cell(user.username), write_cell(user.username, row)]
                reply = client.post(self.sheet + '/operations', {'op_id': str(uuid4()), 'ops': ops}, format='json')
                return reply.data['revision'], user.username
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = sorted(pool.map(edit, [self.a, self.b, self.c], [2, 3, 4]))
        self.assertEqual([r[0] for r in results], [1, 2, 3])
        self.assertEqual(self.client.get(self.sheet).data['cells'], {
            '1:1': results[-1][1], '2:1': 'alice', '3:1': 'bob', '4:1': 'carol',
        })
