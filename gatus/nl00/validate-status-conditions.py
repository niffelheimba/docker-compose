"""Exercise the deployed Gatus parser against real HTTP response codes.
Run on the OCI Docker host from the gatus project directory.
"""
import json
import pathlib
import subprocess
import tempfile
import time
import urllib.request

IMAGE = 'ghcr.io/twin/gatus:v5.38.0@sha256:085ed63da963728965d00a3c78aa6167e3bf135218485b893201758e079e8415'
NODE = 'node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400'
names = ['gatus-condition-fixture', 'gatus-condition-validator']
expected = {}
endpoints = []
for status in [200, 201, 299, 300, 301, 302, 403, 500]:
    for frigate in [False, True]:
        name = f'{status}-frigate-{frigate}'
        expected[name] = 200 <= status <= 299 or (frigate and status in [301, 302])
        conditions = ['[STATUS] >= 200', '[STATUS] <= 302', '[STATUS] != 300'] if frigate else ['[STATUS] >= 200', '[STATUS] <= 299']
        endpoints.append({'name': name, 'url': f'http://{names[0]}:8080/{status}',
                          'interval': '1s', 'client': {'ignore-redirect': True, 'timeout': '5s'},
                          'conditions': conditions})

def docker(*args):
    return subprocess.run(['docker', *args], check=True, stdout=subprocess.DEVNULL)

with tempfile.TemporaryDirectory(prefix='gatus-condition-') as tmp:
    pathlib.Path(tmp, 'config.yaml').write_text(json.dumps({'endpoints': endpoints, 'concurrency': 16}))
    try:
        docker('run', '--rm', '-d', '--name', names[0], '--network', 'gatus_probe', NODE,
               'node', '-e', "require('http').createServer((q,r)=>{r.writeHead(Number(q.url.slice(1)));r.end('fixture')}).listen(8080)")
        docker('run', '--rm', '-d', '--name', names[1], '--network', 'gatus_probe',
               '-p', '127.0.0.1:18089:8080', '-v', f'{tmp}:/config:ro', IMAGE)
        for attempt in range(30):
            try:
                data = json.load(urllib.request.urlopen('http://127.0.0.1:18089/api/v1/endpoints/statuses', timeout=2))
                actual = {e['name']: e['results'][-1]['success'] for e in data if e.get('results')}
                if len(actual) == len(expected):
                    assert actual == expected, (actual, expected)
                    print(f'PASS: {len(expected)} real HTTP status/condition cases')
                    break
            except (OSError, ValueError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Validator did not produce all results')
    finally:
        for name in reversed(names):
            subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
