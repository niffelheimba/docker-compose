"""Read-only CrowdSec v1.8 SQLite/metrics observer. No CrowdSec write/API credentials.

Only named safe columns are read from the source DB (mode=ro, query_only).
Normalized alert history and aggregate samples are retained locally for 90 days.
The authenticated HTTP surface supports GET only and exposes no management API.
"""
import collections
from contextlib import contextmanager
import datetime as dt
import hmac
import ipaddress
import json
import math
import os
import pathlib
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SOURCE = os.environ.get('SOURCE_DB', '/crowdsec-data/crowdsec.db')
HISTORY = os.environ.get('HISTORY_DB', '/state/history.db')
TOKEN_FILE = os.environ.get('TOKEN_FILE', '/run/secrets/observer-token')
MARKER_SINCE_FILE = os.environ.get('MARKER_SINCE_FILE', '/state/block-marker-since')
TRAFFIC_CACHE = {}
INTERVAL = 60
RETENTION = 90 * 86400
LOCK = threading.RLock()
CACHE = {'collected': 0, 'db_ok': False, 'metrics_ok': False, 'decisions': [], 'bouncers': [], 'metrics': {}}


def timestamp(value):
    if not value:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    value = str(value).replace('Z', '+00:00')
    # SQLite/Go timestamps may carry nanoseconds; Python handles microseconds.
    parsed = dt.datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)).timestamp()


def iso(value):
    return dt.datetime.fromtimestamp(value, dt.timezone.utc).isoformat()


@contextmanager
def source_db():
    c = sqlite3.connect(pathlib.Path(SOURCE).as_uri() + '?mode=ro', uri=True, timeout=2)
    try:
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA query_only=ON')
        with c:
            yield c
    finally:
        # sqlite3.Connection.__exit__ ends the transaction but does not close
        # the connection or release its native page cache. Never defer this
        # cleanup to cyclic GC in the long-running collector/HTTP process.
        c.close()


@contextmanager
def history_db():
    c = sqlite3.connect(HISTORY, timeout=5)
    try:
        c.row_factory = sqlite3.Row
        with c:
            yield c
    finally:
        c.close()


def initialize():
    with history_db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS alerts (id TEXT PRIMARY KEY, time REAL, body TEXT)')
        c.execute('CREATE INDEX IF NOT EXISTS alerts_time ON alerts(time)')
        c.execute('CREATE TABLE IF NOT EXISTS samples (time REAL PRIMARY KEY, body TEXT)')


def event_fields(serialized):
    try:
        v = json.loads(serialized)
        if isinstance(v, list):
            return {x.get('key'): x.get('value', '') for x in v if isinstance(x, dict)}
        if isinstance(v, dict):
            return v.get('Meta', v.get('meta', v))
    except (ValueError, TypeError):
        pass
    return {}


def normalize_alert(a, event):
    ip = a.get('source_ip') or a.get('source_value') or ''
    try:
        public = ipaddress.ip_address(ip).is_global
    except ValueError:
        public = False
    lat, lon = a.get('source_latitude'), a.get('source_longitude')
    mapped = public and bool(a.get('source_country')) and lat is not None and lon is not None
    mapped = mapped and -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0)
    kind = a.get('kind') or 'unknown'
    scenario = a.get('scenario') or 'unknown'
    service = str(event.get('target_fqdn') or event.get('http_host') or '')[:253]
    path = str(event.get('uri') or event.get('http_path') or '').split('?', 1)[0].split('#', 1)[0][:512]
    return {
        'id': str(a.get('uuid') or a['id']), 'alert_id': a['id'],
        'time': timestamp(a.get('started_at') or a.get('created_at')),
        'ip': ip, 'scenario': scenario, 'kind': kind, 'service': service or 'Unknown',
        'path': path, 'country': a.get('source_country') or 'Unknown',
        'asn': str(a.get('source_as_number') or ''), 'as_name': a.get('source_as_name') or '',
        'latitude': lat if mapped else None, 'longitude': lon if mapped else None,
        'mapped': bool(mapped), 'events': a.get('events_count') or 0,
        'simulated': bool(a.get('simulated')), 'test': 'appsec-generic-test' in scenario or scenario == 'Northlake-CrowdSec-validation',
        'outcome': 'WAF block' if kind == 'waf' else ('Ban issued' if a.get('remediation') else 'Detection'),
    }


def parse_metrics(text):
    result = collections.defaultdict(float)
    names = {'cs_appsec_reqs_total': 'inspected', 'cs_appsec_block_total': 'waf_blocks',
             'cs_parser_hits_total': 'lines_read',
             'cs_parser_hits_ok_total': 'parsed', 'cs_parser_hits_ko_total': 'unparsed'}
    for line in text.splitlines():
        m = re.match(r'([a-zA-Z_:][\w:]*)(?:\{[^\n]*\})?\s+([-+\deE.]+)(?:\s+\d+)?$', line)
        if m and m[1] in names:
            if m[1].startswith('cs_parser_') and 'type="loki"' not in line:
                continue
            v = float(m[2])
            if math.isfinite(v):
                result[names[m[1]]] += v
    return dict(result)


def collect():
    now = time.time()
    state = {'collected': now, 'db_ok': False, 'metrics_ok': False}
    try:
        with source_db() as c:
            c.execute('BEGIN')
            # Do not SELECT *: source tables also contain machine/bouncer credentials.
            alerts = [dict(x) for x in c.execute('''SELECT id,uuid,created_at,started_at,scenario,kind,remediation,simulated,
                source_ip,source_value,source_country,source_as_number,source_as_name,source_latitude,
                source_longitude,events_count FROM alerts WHERE kind IN ('waf','crowdsec')''')]
            events = {}
            for row in c.execute('SELECT alert_events,serialized FROM events ORDER BY id'):
                if row['alert_events'] not in events:
                    events[row['alert_events']] = event_fields(row['serialized'])
            decisions = []
            for row in c.execute('SELECT id,created_at,"until",scenario,type,scope,value,origin,simulated FROM decisions'):
                d = dict(row)
                expires = timestamp(d['until'])
                if expires > now:
                    decisions.append({'decision_id': d['id'], 'ip': d['value'], 'scope': d['scope'],
                        'origin': d['origin'], 'scenario': d['scenario'], 'action': d['type'],
                        'expires': expires, 'created': timestamp(d['created_at']), 'simulated': bool(d['simulated'])})
            bouncers = []
            for row in c.execute('SELECT name,revoked,type,version,last_pull FROM bouncers'):
                d = dict(row)
                d['last_pull'] = timestamp(d['last_pull'])
                bouncers.append(d)
        with history_db() as h:
            h.executemany('INSERT OR REPLACE INTO alerts VALUES (?,?,?)',
                [(n['id'], n['time'], json.dumps(n)) for a in alerts for n in [normalize_alert(a, events.get(a['id'], {}))]])
            h.execute('DELETE FROM alerts WHERE time < ?', (now - RETENTION,))
        state.update(db_ok=True, decisions=decisions, bouncers=bouncers)
    except Exception as e:
        print('source_read_failed', type(e).__name__, flush=True)
    try:
        with urllib.request.urlopen('http://127.0.0.1:6060/metrics', timeout=5) as r:
            metrics = parse_metrics(r.read(4_000_000).decode())
        state.update(metrics_ok=True, metrics=metrics)
        with history_db() as h:
            h.execute('INSERT INTO samples VALUES (?,?)', (now, json.dumps(metrics)))
            h.execute('DELETE FROM samples WHERE time < ?', (now - RETENTION,))
    except Exception as e:
        print('metrics_read_failed', type(e).__name__, flush=True)
    with LOCK:
        CACHE.update(state)


def poll():
    while True:
        collect()
        time.sleep(INTERVAL)


def get_query(q, key, default=''):
    return q.get(key, [default])[0]


def bounds(q):
    def parse(k, default):
        s = get_query(q, k)
        if not s:
            return default
        try:
            n = float(s)
            return n / 1000 if n > 10_000_000_000 else n
        except ValueError:
            return timestamp(s)
    now = time.time()
    return parse('from', now - 86400), min(parse('to', now), now)


def matches(row, q, decisions=False):
    if decisions:
        is_ip_ban = str(row.get('scope', '')).lower() == 'ip' and row.get('action') == 'ban'
        kind = get_query(q, 'decision_kind')
        if (kind == 'ip_ban' and not is_ip_ban) or (kind == 'other' and is_ip_ban):
            return False
    for key in (['ip', 'scenario', 'origin'] if decisions else ['ip', 'scenario', 'country', 'service']):
        value = get_query(q, key).strip()
        if value and value != 'All' and value.lower() not in str(row.get(key, '')).lower():
            return False
    if not decisions and row.get('test') and get_query(q, 'tests', 'exclude') != 'include':
        return False
    if row.get('simulated') and get_query(q, 'simulated', 'exclude') != 'include':
        return False
    return True


def loki_count(pipeline, start, end):
    seconds = max(1, math.ceil(end - start))
    expr = 'sum(count_over_time(' + pipeline + ' [' + str(seconds) + 's])) or vector(0)'
    url = 'http://loki:3100/loki/api/v1/query?' + urllib.parse.urlencode({'query': expr, 'time': str(end)})
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = json.load(response)
    if payload.get('status') != 'success' or payload['data']['resultType'] != 'vector':
        raise RuntimeError('Request log counts unavailable')
    values = payload['data']['result']
    return round(sum(float(x['value'][1]) for x in values))


def traffic(q):
    requested_start, end = bounds(q)
    # Match numerator/denominator to exactly the same observed period. No guessed historical blocks.
    since = float(pathlib.Path(MARKER_SINCE_FILE).read_text().strip())
    start = max(requested_start, since, end - 30 * 86400)
    if start >= end:
        return [{'total_requests': None, 'blocked_requests': None, 'blocked_percent': None,
                 'coverage_start': iso(since), 'coverage_seconds': 0}]
    ip = get_query(q, 'ip').strip()
    if len(ip) > 128:
        raise ValueError('Source IP filter is too long')
    # Quoted literal substring, never an injected LogQL expression/regex.
    pipeline = ('{source="docker",container="traefik",host=~"nl00-vm-multi-01|nl10-vm-proxyauth-01"}'
                ' |= `"DownstreamStatus"` | json | __error__="" | DownstreamStatus!=""')
    if ip and ip != 'All':
        pipeline += ' | ClientHost=~' + json.dumps('.*' + re.escape(ip) + '.*')
    key = (round(start / 60), round(end / 60), ip)
    with LOCK:
        cached = TRAFFIC_CACHE.get(key)
        if cached and time.time() - cached[0] < 60:
            return cached[1]
    total = loki_count(pipeline, start, end)
    blocked = loki_count(pipeline + ' | downstream_X_Northlake_Crowdsec="ban"', start, end)
    if blocked > total:
        raise RuntimeError('Inconsistent request counts; retry on the next refresh')
    result = [{'total_requests': total, 'blocked_requests': blocked,
               'blocked_percent': 100 * blocked / total if total else None,
               'coverage_start': iso(start), 'coverage_seconds': round(end - start)}]
    with LOCK:
        TRAFFIC_CACHE.clear()
        TRAFFIC_CACHE[key] = (time.time(), result)
    return result


def query(path, q):
    now = time.time()
    with LOCK:
        state = dict(CACHE)
    age = now - state['collected'] if state['collected'] else 1e9
    if path in ['/health', '/status']:
        return [{'time': iso(now), 'collector_age_seconds': round(age, 1),
            'database_read_ok': int(state['db_ok'] and age < 180),
            'metrics_read_ok': int(state['metrics_ok'] and age < 180),
            'last_collection': iso(state['collected']), 'retention_days': 90}]
    if path == '/bouncers':
        return [{'site': x['name'], 'version': x['version'], 'last_pull': iso(x['last_pull']),
                 'pull_age_seconds': round(now - x['last_pull'], 1),
                 'connected': int(not x['revoked'] and now - x['last_pull'] < 120 and state['db_ok'] and age < 180),
                 'revoked': bool(x['revoked'])} for x in state['bouncers']]
    if path == '/traffic':
        return traffic(q)
    if path in ['/decisions', '/decision-summary', '/decision-origins', '/ban-durations']:
        if not state['db_ok'] or age >= 180:
            raise RuntimeError('Decision snapshot unavailable or stale')
        rows = [dict(x, expires=iso(x['expires']), remaining_seconds=max(0, round(x['expires'] - now)),
                     created=iso(x['created'])) for x in state['decisions'] if x['expires'] > now and matches(x, q, True)]
        rows.sort(key=lambda x: (x['origin'] == 'CAPI', x['remaining_seconds']))
        if path == '/ban-durations':
            buckets = [('Under 1 hour', 3600), ('1–4 hours', 14400), ('4–24 hours', 86400),
                       ('1–3 days', 259200), ('Over 3 days', float('inf'))]
            counts = collections.Counter()
            for row in rows:
                if row.get('action') != 'ban':
                    continue
                bucket = next(name for name, upper in buckets if row['remaining_seconds'] <= upper)
                counts[(bucket, row['origin'])] += 1
            return [{'remaining': name, 'origin': origin, 'bans': count}
                    for name, _ in buckets for (bucket, origin), count in counts.items() if bucket == name]
        if path == '/decision-summary':
            return [{'active_decisions': len(rows), 'community_decisions': sum(x['origin'] == 'CAPI' for x in rows),
                     'other_decisions': sum(x['origin'] != 'CAPI' for x in rows), 'snapshot_age_seconds': round(age)}]
        if path == '/decision-origins':
            return [{'origin': k, 'decisions': v} for k, v in collections.Counter(x['origin'] for x in rows).most_common()]
        limit = min(max(int(get_query(q, 'limit', '1000')), 1), 5000)
        return rows[:limit]
    start, end = bounds(q)
    if path in ['/samples', '/metric-summary']:
        if path == '/metric-summary' and (not state['metrics_ok'] or age >= 180):
            raise RuntimeError('Metrics snapshot unavailable or stale')
        with history_db() as h:
            count = h.execute('SELECT COUNT(*) FROM samples WHERE time BETWEEN ? AND ?', (start, end)).fetchone()[0]
            stride = max(1, math.ceil(count / 2000))
            samples = [{'time': iso(x['time']), **json.loads(x['body'])} for x in h.execute(
                '''WITH window AS (SELECT time,body,ROW_NUMBER() OVER (ORDER BY time) AS n
                   FROM samples WHERE time BETWEEN ? AND ?)
                   SELECT time,body FROM window WHERE (n-1) % ? = 0 OR n = ? ORDER BY time''', (start, end, stride, count))]
        if path == '/metric-summary':
            return [{'inspected_since_engine_start': state['metrics'].get('inspected', 0),
                     'waf_blocks_since_engine_start': state['metrics'].get('waf_blocks', 0),
                     'metrics_read_ok': int(state['metrics_ok'] and age < 180)}]
        # Deltas require a prior sample; the first sample is never counted as new traffic.
        # Missing metrics and counter resets are gaps, not measured zero traffic.
        result = []
        for a, b in zip(samples, samples[1:]):
            seconds = timestamp(b['time']) - timestamp(a['time'])
            result.append({'time': b['time'], **{k + '_per_second':
                ((b[k] - a[k]) / seconds if k in a and k in b and b[k] >= a[k] else None)
                for k in ['inspected', 'waf_blocks', 'lines_read', 'parsed']}})
        return result[-5000:]
    with history_db() as h:
        alerts = [json.loads(x[0]) for x in h.execute('SELECT body FROM alerts WHERE time BETWEEN ? AND ? ORDER BY time DESC', (start, end))]
    alerts = [x for x in alerts if matches(x, q)]
    if path == '/summary':
        return [{'alerts': len(alerts), 'waf_alerts': sum(x['kind'] == 'waf' for x in alerts),
                 'behavior_alerts': sum(x['kind'] == 'crowdsec' for x in alerts),
                 'unique_ips': len({x['ip'] for x in alerts}), 'mapped_alerts': sum(x['mapped'] for x in alerts),
                 'unmapped_alerts': sum(not x['mapped'] for x in alerts),
                 'last_alert': iso(max(x['time'] for x in alerts)) if alerts else ''}]
    if path == '/alerts':
        return [dict(x, time=iso(x['time'])) for x in alerts[:5000]]
    if path in ['/countries', '/scenarios', '/services']:
        key = {'/countries': 'country', '/scenarios': 'scenario', '/services': 'service'}[path]
        return [{key: k, 'alerts': v} for k, v in collections.Counter(x[key] for x in alerts).most_common(30)]
    if path in ['/ips', '/map']:
        grouped = {}
        for a in alerts:
            if path == '/map' and not a['mapped']:
                continue
            if a['ip'] not in grouped:
                grouped[a['ip']] = {k: a[k] for k in ['ip', 'country', 'asn', 'as_name', 'latitude', 'longitude']}
                grouped[a['ip']].update(alerts=0, last_seen=iso(a['time']), services=set(), scenarios=set())
            g = grouped[a['ip']];g['alerts'] += 1;g['services'].add(a['service']);g['scenarios'].add(a['scenario'])
        return [dict(g, services=', '.join(sorted(g['services'])), scenarios=', '.join(sorted(g['scenarios'])))
                for g in sorted(grouped.values(), key=lambda x: x['alerts'], reverse=True)[:2000]]
    if path == '/timeline':
        interval = max(60, int((end - start) / 180 / 60) * 60)
        counts = collections.Counter((int(a['time'] // interval) * interval, a['kind']) for a in alerts)
        return [{'time': iso(t), 'WAF alerts': counts[(t, 'waf')], 'Behavior alerts': counts[(t, 'crowdsec')]}
                for t in range(int(start // interval) * interval, int(end // interval) * interval + 1, interval)]
    raise KeyError(path)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log query strings or authorization headers.

    def do_GET(self):
        expected = pathlib.Path(TOKEN_FILE).read_text().strip()
        if not hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + expected):
            self.send_error(401);return
        parsed = urllib.parse.urlsplit(self.path)
        try:
            data = query(parsed.path, urllib.parse.parse_qs(parsed.query, keep_blank_values=True))
            body = json.dumps(data, allow_nan=False).encode()
        except KeyError:
            self.send_error(404);return
        except (ValueError, OverflowError):
            self.send_error(400);return
        except Exception:
            self.send_error(503);return
        ready = parsed.path != '/health' or bool(data[0]['database_read_ok'] and data[0]['metrics_read_ok'])
        self.send_response(200 if ready else 503)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers();self.wfile.write(body)

    def do_POST(self):
        self.send_error(405)

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST


if __name__ == '__main__':
    os.umask(0o077)
    marker = pathlib.Path(MARKER_SINCE_FILE)
    if not marker.exists():
        marker.write_text(str(time.time()))
    initialize()
    threading.Thread(target=poll, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', 9088), Handler).serve_forever()
