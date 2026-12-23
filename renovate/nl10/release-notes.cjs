#!/usr/bin/env node
'use strict';
// Public GitHub REST reads only. Forgejo credentials never leave its API origin.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const MARKER = '<!-- northlake-anonymous-release-notes:v1 -->';
const validRepo = s => /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(s);
function imageRef(value) {
  let ref = value.replace(/^['"]|['"]$/g, '');
  // Report the Git default only; never evaluate host variables or nested expansion.
  const fallback = /^\$\{[A-Za-z_][A-Za-z0-9_]*:-([^${}\s]+)\}$/.exec(ref);
  if (fallback) ref = fallback[1];
  if (ref.includes('$')) return null;
  const [nameTag] = ref.split('@');
  const colon = nameTag.lastIndexOf(':');
  const tagged = colon > nameTag.lastIndexOf('/');
  return { ref, image: (tagged ? nameTag.slice(0, colon) : nameTag).replace(/^docker\.io\//, ''), tag: tagged ? nameTag.slice(colon + 1) : 'latest' };
}
function imageChanges(diff) {
  const changes = [];
  let old = [];
  for (const line of diff.split('\n')) {
    if (line.startsWith('diff --git ') || line.startsWith('@@')) old = [];
    const m = /^([-+])\s*image:\s*([^\s#]+)(?:\s|$)/.exec(line);
    if (!m) continue;
    const ref = imageRef(m[2]);
    if (!ref) continue;
    if (m[1] === '-') old.push(ref);
    else {
      const i = old.findIndex(x => x.image === ref.image);
      if (i >= 0) {
        const before = old.splice(i, 1)[0];
        if (before.ref !== ref.ref) changes.push({ before, after: ref });
      }
    }
  }
  return [...new Map(changes.map(c => [`${c.before.ref}->${c.after.ref}`, c])).values()];
}
function exactRelease(releases, tag, suffix = '') {
  const target = suffix && tag.endsWith(suffix) ? tag.slice(0, -suffix.length) : tag;
  // Publishers such as SeaweedFS use two components; match only actual release tags.
  // Never infer a patch release from a series tag or substitute latest/nearby releases.
  if (!/^v?\d+(?:\.\d+){0,2}(?:[-+][\w.-]+)?$/.test(target)) return null;
  return releases.find(r => !r.draft && [target, target.startsWith('v') ? target.slice(1) : `v${target}`].includes(r.tag_name)) || null;
}
function renderSection(change, source, releases) {
  const { before, after } = change;
  const heading = `### ${after.image}: ${before.tag} → ${after.tag}`;
  if (source?.releaseNotes === 'postgresql') {
    const version = /^(\d+)\.(\d+)(?:-alpine)?$/.exec(after.tag);
    const previous = /^(\d+)\./.exec(before.tag);
    const majorChange = previous && version && previous[1] !== version[1];
    const warning = majorChange
      ? '**Major database upgrade: an image change does not migrate existing data.** Verify application compatibility, back up and test recovery, and run pg_upgrade or dump/restore before deployment. PostgreSQL 18+ Docker images also change the default data-directory layout. Read every intervening major release migration section.\n\n'
      : '';
    const notes = version
      ? `[PostgreSQL ${version[1]}.${version[2]} release notes](https://www.postgresql.org/docs/release/${version[1]}.${version[2]}/)`
      : '[PostgreSQL release notes](https://www.postgresql.org/docs/release/)';
    const digest = before.tag === after.tag ? 'Only the image digest changed; these are version notes, not a changelog for the rebuilt image.\n\n' : '';
    return `${heading}\n\n${warning}${digest}${notes}\n\n[Upgrade policy](https://www.postgresql.org/support/versioning/) · [Docker migration layout](https://github.com/docker-library/postgres/pull/1259).\n\nThis section describes the Compose default; a private environment override may select a different image.`;
  }
  const repo = typeof source === 'string' ? source : source?.repo;
  if (!repo) return `${heading}\n\nNo verified GitHub source mapping is configured for this image.`;
  const link = `https://github.com/${repo}/releases`;
  if (before.tag === after.tag) return `${heading}\n\nOnly the image digest changed. There is no distinct version-tag release to attribute to this update. [Upstream releases](${link}).`;
  const release = exactRelease(releases, after.tag, source?.stripSuffix);
  if (!release) return `${heading}\n\nNo exact published release matched tag \`${after.tag}\` after checking the release list and exact tag endpoints. Notes may not be published yet; a later run will retry. [Upstream releases](${link}).`;
  let body = (release.body || '').trim().replace(/<!-- northlake-anonymous-release-notes:[\s\S]*?-->/g, '').replace(/(^|[^\w])@(?=[\w])/g, '$1＠');
  // Keep upstream references pointing at their upstream repository, not Forgejo.
  body = body.replace(/(^|\s)#(\d+)\b/g, `$1[#$2](https://github.com/${repo}/issues/$2)`);
  body = body.slice(0, 10000) + (body.length > 10000 ? '\n\n_Notes truncated; use the source link for the full text._' : '');
  return `${heading}\n\n[Release ${release.tag_name}](${link}/tag/${encodeURIComponent(release.tag_name)})\n\n${body || '_This release has no written notes._'}`;
}
function createGithubLookup(cache, request, budget, pause = () => new Promise(resolve => setTimeout(resolve, 1000))) {
  let githubRequests = 0;
  async function resource(key, url, list) {
    const existing = cache.entries[key];
    if (existing && existing.expires > Date.now()) return existing.releases;
    if (cache.blockedUntil > Date.now() || githubRequests >= budget) throw Error('Anonymous GitHub allowance deferred');
    githubRequests++;
    const headers = { Accept: 'application/vnd.github+json', 'User-Agent': 'Northlake-Renovate-Release-Notes', 'X-GitHub-Api-Version': '2022-11-28' };
    if (existing?.etag) headers['If-None-Match'] = existing.etag;
    // No credential/header from Forgejo is passed to GitHub.
    const { r, text } = await request(url, headers);
    await pause();
    if (r.status === 403 || r.status === 429 || r.headers.get('x-ratelimit-remaining') === '0') {
      const reset = Number(r.headers.get('x-ratelimit-reset')) * 1000;
      const retry = Number(r.headers.get('retry-after')) * 1000;
      cache.blockedUntil = Math.max(Date.now() + 60000, Number.isFinite(reset) ? reset : 0, Date.now() + (Number.isFinite(retry) ? retry : 0));
    }
    if (r.status === 304 && existing) { existing.expires = Date.now() + (list ? 86400000 : 3600000); return existing.releases; }
    if (r.status === 404) { cache.entries[key] = { releases: [], expires: Date.now() + 300000 }; return []; }
    if (!r.ok) throw Error(`Anonymous GitHub HTTP ${r.status}`);
    const data = JSON.parse(text);
    if (list ? !Array.isArray(data) : !data || typeof data.tag_name !== 'string') throw Error('Invalid GitHub release response');
    const releases = list ? data : [data];
    cache.entries[key] = { releases: releases.map(({ tag_name, body, draft }) => ({ tag_name, body, draft })), expires: Date.now() + (list ? 86400000 : 3600000), etag: r.headers.get('etag') };
    return cache.entries[key].releases;
  }
  return {
    get requests() { return githubRequests; },
    async releases(repo, tag, suffix = '') {
      const releases = await resource(repo, `https://api.github.com/repos/${repo}/releases?per_page=100`, true);
      if (exactRelease(releases, tag, suffix)) return releases;
      const target = suffix && tag.endsWith(suffix) ? tag.slice(0, -suffix.length) : tag;
      if (!/^v?\d+(?:\.\d+){0,2}(?:[-+][\w.-]+)?$/.test(target)) return releases;
      // Cached first pages cannot prove absence of new or older releases.
      const candidates = [target, target.startsWith('v') ? target.slice(1) : `v${target}`];
      if (!target.startsWith('v') && releases.some(r => r.tag_name.startsWith('v'))) candidates.reverse();
      for (const candidate of candidates) {
        const key = `${repo}/tags/${candidate}`;
        const found = await resource(key, `https://api.github.com/repos/${repo}/releases/tags/${encodeURIComponent(candidate)}`, false);
        const match = exactRelease(found, tag, suffix);
        if (match) return [...releases, match];
      }
      return releases;
    },
  };
}

async function main(env = process.env) {
  const dryRun = process.argv.includes('--dry-run') || env.RELEASE_NOTES_DRY_RUN === 'true' || Boolean(env.RENOVATE_DRY_RUN && env.RENOVATE_DRY_RUN !== 'false');
  const endpoint = new URL(env.RENOVATE_ENDPOINT);
  if (endpoint.protocol !== 'https:' || endpoint.username || endpoint.password || endpoint.search || endpoint.hash || !endpoint.pathname.endsWith('/api/v1/')) throw Error('Expected an HTTPS Forgejo /api/v1/ endpoint');
  const repositories = (env.RENOVATE_REPOSITORIES || '').split(',').map(s => s.trim()).filter(Boolean);
  if (!repositories.length || repositories.some(s => !validRepo(s))) throw Error('Expected comma-separated owner/repository names');
  const token = fs.readFileSync(env.RELEASE_NOTES_FORGEJO_TOKEN_FILE || '/run/secrets/renovate_token', 'utf8').trim();
  if (!token) throw Error('Forgejo credential is empty');
  const sources = JSON.parse(fs.readFileSync(env.RELEASE_NOTES_SOURCES || path.join(__dirname, 'release-notes-sources.json'), 'utf8'));
  for (const value of Object.values(sources)) if (!validRepo(typeof value === 'string' ? value : value.repo)) throw Error('Invalid GitHub source mapping');
  const cacheDir = env.RELEASE_NOTES_CACHE_DIR || '/tmp/renovate-release-notes';
  fs.mkdirSync(cacheDir, { recursive: true });
  const cacheFile = path.join(cacheDir, 'github-releases.json');
  let cache = { entries: {}, blockedUntil: 0 };
  try { cache = JSON.parse(fs.readFileSync(cacheFile, 'utf8')); } catch (e) { if (e.code !== 'ENOENT') console.log('release-notes: rebuilding invalid cache'); }
  const budget = Number(env.RELEASE_NOTES_GITHUB_REQUEST_BUDGET || 15);
  if (!Number.isInteger(budget) || budget < 1 || budget > 30) throw Error('GitHub request budget must be 1–30');
  async function request(url, headers, method = 'GET', body) {
    const r = await fetch(url, { headers, method, body: body === undefined ? undefined : JSON.stringify(body), redirect: 'error', signal: AbortSignal.timeout(20000) });
    const text = await r.text();
    if (text.length > 4000000) throw Error('API response too large');
    return { r, text };
  }
  async function forgejo(relative, method = 'GET', body, text = false) {
    const url = new URL(relative, endpoint);
    if (url.origin !== endpoint.origin || !url.pathname.startsWith(endpoint.pathname)) throw Error('Forgejo API boundary violated');
    const result = await request(url, { Authorization: `token ${token}`, Accept: 'application/json', 'Content-Type': 'application/json' }, method, body);
    if (!result.r.ok) throw Error(`Forgejo API HTTP ${result.r.status}`);
    return text ? result.text : JSON.parse(result.text);
  }
  async function pages(relative) {
    const rows = [];
    for (let page = 1; page <= 100; page++) {
      const batch = await forgejo(`${relative}${relative.includes('?') ? '&' : '?'}limit=50&page=${page}`);
      if (!Array.isArray(batch)) throw Error('Expected paginated array');
      rows.push(...batch);
      if (batch.length < 50) return rows;
    }
    throw Error('Pagination limit reached; refusing incomplete comment lookup');
  }
  const github = createGithubLookup(cache, request, budget);
  const me = await forgejo('user');
  let changed = 0, unchanged = 0, errors = 0;
  try {
    for (const repo of repositories) {
      const root = `repos/${repo}/`;
      const pulls = await pages(`${root}pulls?state=open`);
      for (const pr of pulls) {
        if (pr.user?.id !== me.id || !pr.head?.ref?.startsWith('renovate/') || !pr.body?.includes('renovate-debug:')) continue;
        try {
          const diff = await forgejo(`${root}pulls/${pr.number}.diff`, 'GET', undefined, true);
          const changes = imageChanges(diff);
          if (!changes.length) continue;
          const sections = [];
          for (const change of changes) {
            const source = sources[change.after.image];
            const repoName = typeof source === 'string' ? source : source?.repo;
            const releases = repoName && source?.releaseNotes !== 'postgresql' && change.before.tag !== change.after.tag ? await github.releases(repoName, change.after.tag, source?.stripSuffix) : [];
            sections.push(renderSection(change, source, releases));
          }
          const fingerprint = crypto.createHash('sha256').update(JSON.stringify(changes)).digest('hex').slice(0, 16);
          const body = `${MARKER}\n<!-- proposed-images:${fingerprint} -->\n## Upstream release notes\n\nGitHub reads use the public API without an account or token. PostgreSQL links use its official release notes. Notes cover the exact destination version when a match exists; intermediate releases are not included.\n\n${sections.join('\n\n---\n\n')}`.slice(0, 55000);
          const comments = await pages(`${root}issues/${pr.number}/comments`);
          const existing = comments.find(c => c.user?.id === me.id && c.body?.startsWith(MARKER));
          if (existing?.body === body) { unchanged++; console.log(`release-notes: ${repo}#${pr.number} unchanged`); continue; }
          // Recheck open state/head immediately before publishing; never comment on an obsolete head.
          const fresh = await forgejo(`${root}pulls/${pr.number}`);
          if (fresh.state !== 'open' || fresh.head.sha !== pr.head.sha) { console.log(`release-notes: ${repo}#${pr.number} changed while reading; deferred`); continue; }
          if (dryRun) console.log(`release-notes: DRY RUN ${repo}#${pr.number} ${existing ? 'update' : 'create'}\n${body}`);
          else {
            const result = existing ? await forgejo(`${root}issues/comments/${existing.id}`, 'PATCH', { body }) : await forgejo(`${root}issues/${pr.number}/comments`, 'POST', { body });
            console.log(`release-notes: ${repo}#${pr.number} ${existing ? 'updated' : 'created'} comment=${result.id}`);
          }
          changed++;
        } catch (e) { errors++; console.log(`release-notes: ${repo}#${pr.number} deferred: ${e.message}`); }
      }
    }
  } finally {
    const temp = `${cacheFile}.${process.pid}.tmp`;
    fs.writeFileSync(temp, JSON.stringify(cache), { mode: 0o600 });
    fs.renameSync(temp, cacheFile);
  }
  console.log(`release-notes: finished dryRun=${dryRun} changed=${changed} unchanged=${unchanged} deferred=${errors} githubRequests=${github.requests}`);
  if (errors) process.exitCode = 1;
}
module.exports = { imageRef, imageChanges, exactRelease, renderSection, createGithubLookup, main };
if (require.main === module) main().catch(e => { console.error(`release-notes: failed: ${e.message}`); process.exitCode = 1; });
