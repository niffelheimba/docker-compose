#!/usr/bin/env python3
"""Install only the authorized central metrics addition on rootless home Multi.

Receives reviewed repository files as JSON stdin; creates secrets on host only.
Does not restart Loki, change its config, or replace existing Grafana storage.
"""
import crypt
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import yaml


def command(args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('Operation failed: ' + ' '.join(args[:3]))
    return result.stdout


def save(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    os.chmod(path, mode)


def main():
    payload = json.load(sys.stdin)
    root = Path('/home/service/docker-compose/Grafana___Loki')
    state = Path('/home/service/.local/state/northlake-metrics')
    state.mkdir(parents=True, exist_ok=True)
    os.chmod(state, 0o700)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = state / 'backups' / stamp
    backup.mkdir(parents=True)
    os.chmod(backup, 0o700)
    current = (root / 'compose.yaml').read_text()
    if '  prometheus:' not in current and current.strip() != payload['baseline_compose'].strip():
        raise RuntimeError('Live Compose changed since review; refusing replacement')
    shutil.copy2(root / 'compose.yaml', backup / 'compose.yaml')
    database = Path('/home/service/.local/share/docker/volumes/grafanaloki_grafana-data/_data/grafana.db')
    with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as source:
        with sqlite3.connect(backup / 'grafana.db') as destination:
            source.backup(destination)
            if destination.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('Grafana database backup validation failed')
    for name, content in payload['files'].items():
        target = root / name
        if target.exists():
            old = backup / name
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, old)
        save(target, content)
    tls = root / 'config/prometheus/tls'
    tls.mkdir(parents=True, exist_ok=True)
    os.chmod(tls, 0o700)
    if not (state / 'ca.key').exists():
        command(['openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-nodes', '-days', '3650',
                 '-keyout', str(state / 'ca.key'), '-out', str(tls / 'ca.crt'),
                 '-subj', '/CN=Northlake metrics private CA'])
        command(['openssl', 'req', '-newkey', 'rsa:3072', '-nodes',
                 '-keyout', str(tls / 'server.key'), '-out', str(tls / 'server.csr'),
                 '-subj', '/CN=Northlake Prometheus'])
        save(tls / 'server.ext', 'subjectAltName=DNS:prometheus,IP:10.10.60.200,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n')
        command(['openssl', 'x509', '-req', '-in', str(tls / 'server.csr'),
                 '-CA', str(tls / 'ca.crt'), '-CAkey', str(state / 'ca.key'),
                 '-CAcreateserial', '-days', '365', '-out', str(tls / 'server.crt'),
                 '-extfile', str(tls / 'server.ext')])
    for key in tls.glob('*.key'):
        os.chmod(key, 0o600)
    os.chmod(state / 'ca.key', 0o600)
    bundle_path = state / 'credentials.json'
    bundle = json.loads(bundle_path.read_text()) if bundle_path.exists() else {'passwords': {}}
    for username in payload['usernames'] + ['grafana']:
        bundle['passwords'].setdefault(username, secrets.token_urlsafe(32))
    bundle['ca'] = (tls / 'ca.crt').read_text()
    save(bundle_path, json.dumps(bundle), 0o600)
    web = {'tls_server_config': {'cert_file': '/etc/prometheus/tls/server.crt',
                                  'key_file': '/etc/prometheus/tls/server.key', 'min_version': 'TLS12'},
           'basic_auth_users': {username: crypt.crypt(password, crypt.mksalt(crypt.METHOD_BLOWFISH, rounds=4096))
                                for username, password in bundle['passwords'].items()}}
    save(root / 'config/prometheus/web.yml', yaml.safe_dump(web), 0o600)
    ca_env = bundle['ca'].strip().replace('\n', '\\n')
    save(root / '.env.metrics', f'PROMETHEUS_GRAFANA_PASSWORD={bundle["passwords"]["grafana"]}\nPROMETHEUS_CA_CERT="{ca_env}\\n"\n', 0o600)
    image = payload['image']
    command(['docker', 'run', '--rm', '--entrypoint', '/bin/promtool',
             '-v', str(root / 'config/prometheus') + ':/etc/prometheus:ro',
             image, 'check', 'config', '/etc/prometheus/prometheus.yml'])
    command(['docker', 'compose', '-f', str(root / 'compose.yaml'), 'config', '--quiet'])
    command(['docker', 'volume', 'create', 'grafanaloki_prometheus-data'])
    # The image's /prometheus initially belongs to nobody. The long-running
    # rootless-root process deliberately drops all capabilities, including DAC
    # override, so initialize only this new volume's root to its runtime UID.
    command(['docker', 'run', '--rm', '--user', '0:0', '--entrypoint', '/bin/chown',
             '-v', 'grafanaloki_prometheus-data:/prometheus', image, '0:0', '/prometheus'])
    command(['docker', 'compose', '-f', str(root / 'compose.yaml'), 'up', '-d', '--no-deps', 'prometheus', 'grafana'])
    print(json.dumps({'status': 'deployed', 'backup': str(backup), 'files': list(payload['files']),
                      'services': ['prometheus', 'grafana'], 'loki_restarted': False}))


if __name__ == '__main__':
    main()
