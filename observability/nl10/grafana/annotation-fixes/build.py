#!/usr/bin/env python3
"""Build annotation-only patches from an operator's current provisioning export."""
import argparse
import json
import re
from pathlib import Path

LABEL = re.compile(r'\$labels\.([A-Za-z_][A-Za-z0-9_]*)')
NUMBER = re.compile(r'{{\s*printf\s+("[^"\n]+")\s+\$values\.([A-Za-z0-9_]+)\.Value\s*}}')
MISSING = {
    'host': 'host unavailable', 'resource': 'resource unavailable',
    'container': 'container unavailable', 'compose_project': 'project unavailable',
    'component': 'component unavailable', 'reason': 'reason unavailable',
    'check': 'check unavailable', 'group': 'group unavailable',
    'kuma_id': 'monitor ID unavailable', 'name': 'endpoint name unavailable',
    'job_name': 'job name unavailable', 'device': 'device unavailable',
}


def rewrite(text, fixed, url=False):
    # A range checks existence even for typed maps with missingkey=zero. A missing
    # ref must say unavailable, not render a fabricated zero-valued measurement.
    def number(m):
        fmt, ref = m.groups()
        return ('{{ $display := "unavailable" }}'
                '{{ range $ref, $number := $values }}'
                '{{ if eq $ref ' + json.dumps(ref) + ' }}'
                '{{ $display = printf ' + fmt + ' $number.Value }}'
                '{{ end }}{{ end }}{{ $display }}')
    text = NUMBER.sub(number, text)

    def template(m):
        body = m.group(1)
        # All current label uses are direct substitutions. Refuse unexpected
        # compound expressions instead of silently changing their meaning.
        direct = re.fullmatch(r'\s*\$labels\.([A-Za-z_][A-Za-z0-9_]*)\s*', body)
        if not direct:
            if LABEL.search(body):
                raise ValueError('Unsupported compound label template: ' + body)
            return m.group(0)
        key = direct.group(1)
        if key in fixed:
            return str(fixed[key])
        fallback = 'All' if url else MISSING.get(key, key + ' unavailable')
        return '{{ or (index $labels ' + json.dumps(key) + ') ' + json.dumps(fallback) + ' }}'
    return re.sub(r'{{(.*?)}}', template, text)


def build(rules):
    patches = []
    for rule in rules:
        before = rule.get('annotations', {})
        # Only hosts/resources explicitly fixed on this rule are constants.
        fixed = {k: v for k, v in rule.get('labels', {}).items()
                 if k in ('host', 'resource')}
        after = {k: rewrite(v, fixed, k.endswith('url')) for k, v in before.items()}
        if after != before:
            patches.append({'uid': rule['uid'], 'title': rule['title'], 'fixed_labels': fixed,
                            'expected_annotations': before, 'annotations': after})
    return {'schema_version': 1, 'patches': patches}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('export', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    patches = build(json.loads(args.export.read_text(encoding='utf-8-sig')))
    args.output.write_text(json.dumps(patches, indent=2) + '\n', encoding='utf-8')
    print(f"Prepared {len(patches['patches'])} annotation-only patches")
