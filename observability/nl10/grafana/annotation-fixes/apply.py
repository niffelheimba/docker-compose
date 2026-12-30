#!/usr/bin/env python3
"""Guarded Grafana provisioning API annotation updates; dry-run by default.

Uses existing GRAFANA_URL/GRAFANA_TOKEN credentials. Does not create credentials,
change alert identities/conditions, send test notifications, or mutate OpsiMate.
"""
import argparse
import copy
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


def api(method, path, body=None, disable_provenance=False):
    url = os.environ['GRAFANA_URL'].rstrip('/') + path
    headers = {'Authorization': 'Bearer ' + os.environ['GRAFANA_TOKEN'],
               'Content-Type': 'application/json'}
    if disable_provenance:
        headers['X-Disable-Provenance'] = 'true'
    request = Request(url, data=None if body is None else json.dumps(body).encode(),
                      headers=headers, method=method)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def comparable(rule):
    return {k: v for k, v in rule.items() if k not in ('annotations', 'updated')}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--patches', type=Path, default=Path(__file__).with_name('annotation-patches.json'))
    p.add_argument('--apply', action='store_true')
    p.add_argument('--backup', type=Path, help='New private backup path, required with --apply')
    p.add_argument('--rollback', type=Path, help='Restore annotations from a previous backup')
    args = p.parse_args()
    if args.apply and not args.backup:
        p.error('--apply requires --backup')
    patches = json.loads(args.patches.read_text())['patches']
    restores = {r['uid']: r for r in json.loads(args.rollback.read_text())} if args.rollback else None
    live = {r['uid']: r for r in api('GET', '/api/v1/provisioning/alert-rules')}
    changes = []
    for patch in patches:
        uid = patch['uid']
        if restores is not None and uid not in restores:
            continue
        current = live[uid]
        for label, value in patch['fixed_labels'].items():
            if current.get('labels', {}).get(label) != value:
                raise RuntimeError(f'{uid}: fixed label changed; rebuild/review patch')
        target = restores[uid]['annotations'] if restores else patch['annotations']
        expected = patch['annotations'] if restores else patch['expected_annotations']
        if current.get('annotations', {}) == target:
            continue
        if current.get('annotations', {}) != expected:
            raise RuntimeError(f'{uid}: concurrent/unexpected annotation change; stopped')
        changes.append((current, target))
    print(f'Preflight: {len(changes)} annotation-only changes; {len(patches)-len(changes)} already current')
    if not args.apply:
        return
    args.backup.parent.mkdir(parents=True, exist_ok=True)
    # Never overwrite a recovery reference.
    fd = os.open(args.backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as out:
        json.dump([r for r, _ in changes], out, indent=2)
    for before, annotations in changes:
        path = '/api/v1/provisioning/alert-rules/' + before['uid']
        latest = api('GET', path)
        if latest != before:
            raise RuntimeError(f'{before["uid"]}: concurrent rule change; stopped')
        updated = copy.deepcopy(latest)
        updated['annotations'] = annotations
        for readonly in ('updated', 'provenance'):
            updated.pop(readonly, None)
        api('PUT', path, updated, disable_provenance=not before.get('provenance'))
        after = api('GET', path)
        if after.get('annotations') != annotations or comparable(after) != comparable(before):
            raise RuntimeError(f'{before["uid"]}: readback differs; inspect backup before continuing')
        print(before['uid'] + ': verified annotations only')


if __name__ == '__main__':
    main()
