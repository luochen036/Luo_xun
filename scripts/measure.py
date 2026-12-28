"""Loopback protocol measurements. Creates test data. See docs/性能测试.md."""
import argparse
import asyncio
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPConnection
import json
from math import ceil
import os
from pathlib import Path
import platform
import random
import secrets
import statistics
import subprocess
import sys
from time import perf_counter_ns
from uuid import uuid4

import websockets

MIB = 1024**2
ZERO = perf_counter_ns()


def ms():
    return (perf_counter_ns() - ZERO) / 1e6


def emit(event, **fields):
    print(json.dumps(dict(event=event, at_ms=ms(), **fields)), flush=True)


def check(ok, label):
    if not ok:
        raise ValueError(label)


def stats(values):
    if not values:
        return {'n': 0}
    return dict(n=len(values), mean_ms=statistics.mean(values), median_ms=statistics.median(values),
                p95_ms=sorted(values)[ceil(len(values)*.95)-1], max_ms=max(values))


def git(*args):
    result = subprocess.run(['git', *args], cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, check=False)
    return result.stdout.strip().decode('ascii', 'replace') if not result.returncode else None


class Client:
    def __init__(self, name, port):
        self.name, self.port = name, port
        self.headers = {'X-LX-Client': 'desktop'}
        self.messages = []
        self.pending = {}
        self.applied = {}
        self.reader = None

    def request(self, path, data=None, **headers):
        method = 'GET' if data is None else 'POST'
        if isinstance(data, bytes):
            method = 'PUT'
            headers['Content-Type'] = 'application/octet-stream'
        elif data is not None:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(data).encode()
        conn = HTTPConnection('127.0.0.1', self.port, timeout=60)
        try:
            conn.request(method, '/api/v1/'+path, data, self.headers | headers)
            response = conn.getresponse()
            check(200 <= response.status < 300, f'{method} {path}: HTTP {response.status}')
            body = response.read()
            if 'Range' in headers:
                check(response.status == 206, 'range ignored')
                return body
            return json.loads(body) if body else None
        finally:
            conn.close()

    async def api(self, path, data=None, **headers):
        return await asyncio.to_thread(self.request, path, data, **headers)

    async def register(self):
        result = await self.api('auth/register', {'username': 'bench_'+uuid4().hex[:16],
                                                  'password': secrets.token_urlsafe(24)})
        self.user = result['user']
        self.headers['Authorization'] = 'Bearer '+result['access']

    async def connect(self):
        start = ms()
        ticket = await self.api('realtime/ticket', {})
        self.ws = await websockets.connect(f'ws://127.0.0.1:{self.port}/ws/realtime',
                                           proxy=None, ping_interval=None)
        await self.ws.send(json.dumps({'ticket': ticket['ticket']}))
        check(json.loads(await asyncio.wait_for(self.ws.recv(), 10))['type'] == 'hello', 'hello')
        emit('connected', client=self.name, start_ms=start)
        self.reader = asyncio.create_task(self.listen())

    async def listen(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time()+15
        while True:
            if loop.time() >= deadline:
                await self.ws.send('{"type":"ping"}')
                deadline = loop.time()+15
            try:
                async with asyncio.timeout_at(deadline):
                    frame = json.loads(await self.ws.recv())
            except TimeoutError:
                continue
            except websockets.ConnectionClosedOK:
                return
            if frame['type'] in ('message.created', 'sheet.revised'):
                self.receive(frame['data'], 'ws')

    async def close(self):
        if self.reader:
            await self.ws.close()
            await self.reader
            self.reader = None
            emit('closed', client=self.name)

    def receive(self, data, source):
        received = ms()
        if 'client_msg_id' in data:
            self.messages.append((data, received, source))
            emit('message', client=self.name, source=source, received_ms=received,
                 client_msg_id=data['client_msg_id'], seq=data['seq'])
            return
        rev = data['revision']
        check(rev > self.state['revision'] and rev not in self.pending, 'duplicate revision')
        self.pending[rev] = data, received, source
        while self.state['revision']+1 in self.pending:
            rev = self.state['revision']+1
            item, arrival, via = self.pending.pop(rev)
            for op in item['ops']:
                check(op['type'] == 'set_cell', 'unexpected operation')
                self.state['cells'][f"{op['row_id']}:{op['col_id']}"] = op['value']
            self.state['revision'] = rev
            applied = ms()
            self.applied[rev] = item, applied, via
            emit('revision', client=self.name, source=via, received_ms=arrival,
                 applied_ms=applied, revision=rev, op_id=item['op_id'])


async def history(client, path, after):
    rows = []
    while True:
        page = await client.api(f'{path}?after_seq={after}&limit=100')
        rows.extend(page['items'])
        if not page['has_more']:
            return rows
        check(page['next_cursor'] > after, 'message cursor')
        after = page['next_cursor']


async def send(client, path, number, sent):
    key = str(uuid4())
    body = dict(client_msg_id=key, content=f'{client.name}-{number}')
    start = ms()
    ack = await client.api(path, body)
    end = ms()
    check(body.items() <= ack.items() and ack['sender_id'] == client.user['id'], 'message ack')
    sent[key] = client.name, start, ack
    emit('sent', client=client.name, number=number, client_msg_id=key, seq=ack['seq'],
         sent_ms=start, ack_ms=end, created_at=ack['created_at'])


async def chat_test(clients, path, count):
    sent = {}

    async def stream(client):
        for i in range(1, count+1):
            await send(client, path, i, sent)

    await asyncio.gather(*(stream(c) for c in clients))
    await asyncio.sleep(2)  # Fixed observation tail, including duplicates after the last ACK.
    cutoff = ms()
    rows = await history(clients[0], path, 0)
    stored = {r['client_msg_id']: r for r in rows}
    emit('history', D=len(stored), rows=len(rows), cutoff_ms=cutoff)
    check(stored == {k: v[2] for k, v in sent.items()} and
          [r['seq'] for r in rows] == list(range(1, len(sent)+1)), 'message history mismatch')
    for c in clients:
        expected = {key for key, (name, _, _) in sent.items() if name != c.name}
        first = {}
        total = 0
        for data, arrival, via in c.messages:
            key = data['client_msg_id']
            check(stored.get(key) == data and via == 'ws', 'unexpected message')
            if key in expected and arrival <= cutoff:
                first.setdefault(key, arrival-sent[key][1])
                total += 1
        t, u = len(expected), len(first)
        emit('chat_summary', client=c.name, T=t, D=len(expected & stored.keys()), R=total, U=u,
             loss=(t-u)/t, duplicate=(total-u)/t, missing=sorted(expected-first.keys()),
             latency=stats(list(first.values())))
    return sent


async def collaborate(clients, chat, sheet, sent):
    a, b, c = clients
    edits = {}
    initial = a.state
    row = initial['rows'][0]
    columns = initial['columns']

    async def edit(client, col, value):
        body = dict(op_id=str(uuid4()), ops=[dict(type='set_cell', row_id=row, col_id=col, value=value)])
        start = ms()
        ack = await client.api(sheet+'/operations', body)
        end = ms()
        rev = ack['revision']
        check(body.items() <= ack.items() and ack['actor_id'] == client.user['id'] and rev not in edits,
              'operation ack')
        edits[rev] = client.name, start, ack
        emit('edit', client=client.name, sent_ms=start, ack_ms=end, revision=rev,
             op_id=body['op_id'], committed_at=ack['committed_at'], column=col, marker=value)

    async def synced():
        async with asyncio.timeout(10):
            while any(x.state['revision'] != len(edits) for x in clients):
                await asyncio.sleep(.01)
        expected = {}
        for rev in range(1, len(edits)+1):
            op = edits[rev][2]['ops'][0]
            expected[f"{row}:{op['col_id']}"] = op['value']
        for x in clients:
            snapshot = await x.api(sheet)
            check(snapshot == x.state and snapshot['cells'] == expected, 'convergence')
            emit('converged', client=x.name, revision=len(edits), cells=expected,
                 snapshot_sha256=sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest())

    await asyncio.gather(*(edit(x, columns[i], x.name) for i, x in enumerate(clients)))
    await asyncio.gather(*(edit(x, columns[3], 'shared-'+x.name) for x in clients))
    await synced()
    await c.close()
    seq = 0
    seen = {m['seq'] for m, _, _ in c.messages}
    while seq+1 in seen:
        seq += 1
    rev = c.state['revision']
    emit('offline', client=c.name, after_seq=seq, after_rev=rev)
    await send(a, chat, 'offline', sent)
    await edit(b, columns[4], 'offline')
    await c.connect()
    missed = await history(c, chat, seq)
    check(missed and missed[-1] == sent[missed[-1]['client_msg_id']][2] and
          [m['seq'] for m in missed] == list(range(seq+1, len(sent)+1)), 'message catch-up')
    for m in missed:
        check(m == sent[m['client_msg_id']][2], 'message content')
        c.receive(m, 'http')
    page = await c.api(f'{sheet}/revisions?after_rev={rev}')
    check(len(page['items']) == 1 and not page['has_more'], 'revision catch-up')
    c.receive(page['items'][0], 'http')
    emit('recovered', messages=len(missed), revision=c.state['revision'])
    await send(b, chat, 'online', sent)
    await edit(a, columns[5], 'online')
    await synced()
    async with asyncio.timeout(10):
        while not any(m['seq'] == len(sent) and via == 'ws' for m, _, via in c.messages):
            await asyncio.sleep(.01)
    for x in clients:
        delays = []
        for rev, (actor, start, ack) in sorted(edits.items()):
            item, applied, via = x.applied[rev]
            check(item == ack, 'revision mismatch')
            if actor != x.name and via == 'ws':
                delays.append(applied-start)
        emit('sheet_summary', client=x.name, latency=stats(delays))


async def transfer(sender, receiver, size):
    upload = await sender.api('files/uploads', dict(name='bench.bin', size=size))
    path = 'files/uploads/'+upload['upload_id']
    chunk = upload['chunk_size']
    rng = random.Random(19)
    source, target = sha256(), sha256()
    emit('upload', upload_id=upload['upload_id'], size=size, chunk_bytes=chunk)
    for index, offset in enumerate(range(0, size, chunk)):
        end = min(size, offset+chunk)
        block = rng.randbytes(end-offset)
        source.update(block)
        before = ms()
        if not index:
            start = before
        ack = await sender.api(f'{path}/chunks/{index}', block,
                               **{'Content-Range': f'bytes {offset}-{end-1}/{size}'})
        check(ack['received_bytes'] == end and not ack['duplicate'], 'chunk confirmation')
        emit('chunk', index=index, start_ms=before, offset=offset, confirmed=end)
    merge_start = ms()
    result = await sender.api(path+'/complete', dict(sha256=source.hexdigest()))
    merged = ms()
    check(result['server_sha256'] == source.hexdigest(), 'merge hash')
    transfer_info = await sender.api('transfers', dict(file_id=result['file_id'], recipient_id=receiver.user['id']))
    download = ms()
    received = 0
    while received < size:
        end = min(size, received+chunk)
        block = await receiver.api(f"files/{result['file_id']}/content", Range=f'bytes={received}-{end-1}')
        check(len(block) == end-received, 'range length')
        target.update(block)
        received += len(block)
        emit('range', received=received, length=len(block))
    check(target.digest() == source.digest(), 'download hash')
    verified = ms()
    final = await receiver.api(f"transfers/{transfer_info['id']}/verification", dict(sha256=target.hexdigest()))
    check(final['status'] == 'completed', 'verification status')
    emit('file_summary', transfer_id=transfer_info['id'], start_ms=start, merge_start_ms=merge_start,
         merged_ms=merged, download_ms=download, verified_ms=verified, received_bytes=received,
         sender_sha256=source.hexdigest(), server_sha256=result['server_sha256'],
         receiver_sha256=target.hexdigest(), retries=0, MiB_s=received/MIB*1000/(verified-start))


async def run(args):
    status = git('status', '--porcelain', '--', 'server', 'scripts/measure.py')
    emit('run', utc=datetime.now(UTC).isoformat(), python=platform.python_version(),
         websockets=websockets.__version__, os=platform.system(), release=platform.release(),
         machine=platform.machine(), logical_cpus=os.cpu_count(), git=git('rev-parse', 'HEAD'),
         dirty=None if status is None else bool(status), script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
         network='HTTP+WS 127.0.0.1', clients=3, **vars(args))
    clients = [Client(name, args.port) for name in 'ABC']
    a, b, c = clients
    for x in clients:
        await x.register()
    space = (await a.api('spaces', dict(name='bench')))['id']
    for x in (b, c):
        req = await a.api('friends/requests', dict(to_user_id=x.user['id']))
        await x.api(f"friends/requests/{req['id']}/accept", {})
        await a.api(f'spaces/{space}/members', dict(username=x.user['username']))
        await x.api(f'spaces/{space}/accept', {})
    group = await a.api('conversations', dict(type='group', name='bench', member_ids=[b.user['id'], c.user['id']]))
    chat = f"conversations/{group['id']}/messages"
    sheet = 'sheets/'+(await a.api(f'spaces/{space}/sheets', dict(title='bench')))['id']
    try:
        for x in clients:
            x.state = await x.api(sheet)
            await x.connect()
        sent = await chat_test(clients, chat, args.count)
        await collaborate(clients, chat, sheet, sent)
        await transfer(a, c, args.mib*MIB)
    finally:
        await asyncio.gather(*(x.close() for x in clients))
    emit('finished')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--count', type=int, default=20, help='messages per sender')
    parser.add_argument('--mib', type=int, default=100, help='file size in MiB')
    options = parser.parse_args()
    if not (1 <= options.port <= 65535 and 1 <= options.count <= 1000 and 1 <= options.mib <= 512):
        parser.error('port 1..65535, count 1..1000, mib 1..512')
    try:
        asyncio.run(run(options))
    except Exception as exc:
        emit('failed', error=type(exc).__name__, reason=str(exc) if type(exc) is ValueError else None)
        sys.exit(1)
