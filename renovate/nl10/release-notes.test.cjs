const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { imageChanges, exactRelease, renderSection, main } = require('./release-notes.cjs');
test('Compose diff pairs exact changed images, deduplicates replicas and skips interpolation', () => {
  const hunk = '@@ -1 +1 @@\n- image: ghcr.io/a/b:v1.0.0@sha256:aaa\n+ image: ghcr.io/a/b:v1.1.0@sha256:bbb\n';
  const changes = imageChanges(hunk + hunk + '@@\n- image: ${IMAGE}:1\n+ image: ${IMAGE}:2\n');
  assert.equal(changes.length, 1);
  assert.equal(changes[0].before.tag, 'v1.0.0');
  assert.equal(changes[0].after.tag, 'v1.1.0');
});
test('release selection never substitutes latest, partial or nearby versions', () => {
  const releases = [{ tag_name: 'v1.2.3', body: 'correct' }, { tag_name: 'v1.2.4', body: 'wrong' }];
  assert.equal(exactRelease(releases, '1.2.3').body, 'correct');
  assert.equal(exactRelease(releases, '1.2.3-rootless', '-rootless').body, 'correct');
  for (const tag of ['latest', '1.2', 'v1.2.5']) assert.equal(exactRelease(releases, tag), null);
  assert.equal(exactRelease([{ tag_name: 'v1.2.3', draft: true }], 'v1.2.3'), null);
  assert.equal(exactRelease([{ tag_name: '4.47', body: 'publisher full version' }], '4.47').body, 'publisher full version');
  assert.equal(exactRelease([{ tag_name: '124', body: 'browser release' }], '124').body, 'browser release');
  assert.equal(exactRelease([{ tag_name: 'v8.12.2', body: 'redis release' }], '8.12.2-alpine', '-alpine').body, 'redis release');
});

test('Compose image defaults produce PostgreSQL migration notes; unresolved expressions stay skipped', () => {
  const diff = '@@\n- image: ${FLUXER_POSTGRES_IMAGE:-postgres:16.16-alpine@sha256:aaa}\n+ image: ${FLUXER_POSTGRES_IMAGE:-postgres:19.0-alpine@sha256:bbb}\n';
  const [change] = imageChanges(diff);
  assert.equal(change.after.image, 'postgres');
  const body = renderSection(change, { repo: 'postgres/postgres', releaseNotes: 'postgresql' }, []);
  assert.match(body, /Major database upgrade/);
  assert.match(body, /pg_upgrade or dump\/restore/);
  assert.match(body, /https:\/\/www.postgresql.org\/docs\/release\/19.0\//);
  assert.match(body, /Compose default/);
  const digest = renderSection({ before: change.before, after: { ...change.before, ref: 'new-digest' } }, { releaseNotes: 'postgresql' }, []);
  assert.match(digest, /Only the image digest changed/);
  assert.doesNotMatch(digest, /Major database upgrade/);
  assert.deepEqual(imageChanges('@@\n- image: ${IMAGE}:16\n+ image: ${IMAGE}:19\n'), []);
  assert.deepEqual(imageChanges('@@\n- image: ${IMAGE:-${REGISTRY}/postgres:16}\n+ image: ${IMAGE:-${REGISTRY}/postgres:19}\n'), []);
});
test('same-tag digest changes never acquire unrelated release notes', () => {
  const [c] = imageChanges('@@\n- image: a/b:latest@sha256:aaa\n+ image: a/b:latest@sha256:bbb');
  assert.match(renderSection(c, 'a/b', [{ tag_name: 'latest', body: 'UNRELATED' }]), /Only the image digest changed/);
  assert.doesNotMatch(renderSection(c, 'a/b', []), /UNRELATED/);
});
test('end-to-end: anonymous reads, dry-run, one comment, update and idempotency', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'notes-test-'));
  fs.writeFileSync(path.join(dir, 'token'), 'forgejo-test-secret');
  fs.writeFileSync(path.join(dir, 'sources.json'), JSON.stringify({ 'a/b': 'a/b' }));
  const env = { RENOVATE_ENDPOINT: 'https://forgejo.example/api/v1/', RENOVATE_REPOSITORIES: 'a/config', RELEASE_NOTES_FORGEJO_TOKEN_FILE: path.join(dir, 'token'), RELEASE_NOTES_SOURCES: path.join(dir, 'sources.json'), RELEASE_NOTES_CACHE_DIR: dir };
  let comments = [], writes = 0, github = 0, target = 'v1.1.0';
  const saved = global.fetch;
  global.fetch = async (url, options) => {
    url = String(url);
    let data;
    if (url.startsWith('https://api.github.com/')) {
      github++;
      assert.equal(options.headers.Authorization, undefined);
      assert.equal(options.redirect, 'error');
      data = [{ tag_name: 'v1.1.0', body: 'Fixes #42 thanks @someone' }, { tag_name: 'v1.2.0', body: 'More fixes' }];
    } else {
      assert.equal(new URL(url).origin, 'https://forgejo.example');
      assert.equal(options.headers.Authorization, 'token forgejo-test-secret');
      const p = new URL(url).pathname;
      if (p.endsWith('/user')) data = { id: 7 };
      else if (p.endsWith('/pulls')) data = [{ number: 1, user: { id: 7 }, body: '<!--renovate-debug:abc-->', head: { ref: 'renovate/a-b', sha: 'head' } }, { number: 2, user: { id: 99 }, body: 'renovate-debug:', head: { ref: 'renovate/other' } }];
      else if (p.endsWith('.diff')) return new Response(`@@\n- image: a/b:v1.0.0\n+ image: a/b:${target}`);
      else if (p.endsWith('/pulls/1')) data = { state: 'open', head: { sha: 'head' } };
      else if (options.method === 'POST') { writes++; data = { id: 12, user: { id: 7 }, ...JSON.parse(options.body) }; comments.push(data); }
      else if (options.method === 'PATCH') { writes++; data = { ...comments[0], ...JSON.parse(options.body) }; comments[0] = data; }
      else if (p.endsWith('/comments')) data = comments;
      else throw Error('Unexpected URL ' + url);
    }
    return new Response(JSON.stringify(data), { headers: { 'content-type': 'application/json' } });
  };
  try {
    await main({ ...env, RELEASE_NOTES_DRY_RUN: 'true' }); assert.equal(writes, 0);
    await main(env); assert.equal(writes, 1); assert.equal(comments.length, 1);
    assert.match(comments[0].body, /github.com\/a\/b\/issues\/42/);
    assert.doesNotMatch(comments[0].body, /@someone/);
    await main(env); assert.equal(writes, 1); assert.equal(github, 1);
    target = 'v1.2.0'; await main(env); assert.equal(writes, 2); assert.equal(comments.length, 1);
  } finally { global.fetch = saved; fs.rmSync(dir, { recursive: true, force: true }); }
});
const { createGithubLookup } = require('./release-notes.cjs');
test('fresh stale list falls back to exact tag, normalizes suffix and caches match', async () => {
  const cache = { entries: { 'grafana/grafana': { expires: Date.now() + 86400000, releases: [{ tag_name: 'v13.4.0' }] } } };
  const urls = [];
  const lookup = createGithubLookup(cache, async (url, headers) => {
    urls.push(url); assert.equal(headers.Authorization, undefined);
    assert.ok(url.endsWith('/releases/tags/v13.4.1'));
    return { r: new Response(), text: JSON.stringify({ tag_name: 'v13.4.1', body: 'Actual notes' }) };
  }, 15, async () => {});
  assert.equal(exactRelease(await lookup.releases('grafana/grafana', '13.4.1-alpine', '-alpine'), '13.4.1').body, 'Actual notes');
  await lookup.releases('grafana/grafana', '13.4.1'); assert.equal(urls.length, 1);
});
test('missing exact tags retry after short negative cache; errors and budget defer', async () => {
  const cache = { entries: { 'a/b': { expires: Date.now() + 86400000, releases: [] } } };
  let available = false, calls = 0;
  const request = async url => { calls++; return available && url.endsWith('/v1.2.3') ? { r: new Response(), text: JSON.stringify({ tag_name: 'v1.2.3', body: 'New' }) } : { r: new Response('', { status: 404 }), text: '' }; };
  let lookup = createGithubLookup(cache, request, 15, async () => {});
  assert.deepEqual(await lookup.releases('a/b', '1.2.3'), []); assert.equal(calls, 2);
  await lookup.releases('a/b', '1.2.3'); assert.equal(calls, 2);
  for (const [key, value] of Object.entries(cache.entries)) if (key.includes('/tags/')) { assert.ok(value.expires <= Date.now() + 300000); value.expires = 0; }
  available = true; assert.equal(exactRelease(await lookup.releases('a/b', '1.2.3'), '1.2.3').body, 'New');
  lookup = createGithubLookup(cache, async () => ({ r: new Response('', { status: 429, headers: { 'retry-after': '120' } }), text: '' }), 15, async () => {});
  await assert.rejects(lookup.releases('a/b', '2.0.0'), /HTTP 429/);
  await assert.rejects(lookup.releases('a/b', '2.0.0'), /allowance deferred/);
  assert.equal(lookup.requests, 1); assert.ok(cache.blockedUntil > Date.now());
  cache.blockedUntil = 0;
  lookup = createGithubLookup(cache, request, 1, async () => {});
  await assert.rejects(lookup.releases('a/b', '3.0.0'), /allowance deferred/);
  assert.equal(lookup.requests, 1);
});
