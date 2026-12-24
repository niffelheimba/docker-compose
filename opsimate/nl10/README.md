# OpsiMate at Northlake

Home Multi (`PVE2-VM202_Internal-Multi-01`, `10.10.60.200`) runs OpsiMate
0.1.11: backend, worker, frontend and read-only MCP. Release digests are pinned;
their APP_COMMIT matches upstream `0403a4c`.
Private URL: https://alerts.home.northlake.dev. Existing wildcard DNS points to
ProxyAuth; `../../traefik/nl10/config/opsimate.yml` routes UI and API separately
with trusted TLS and the existing `private-net` middleware.

Runtime project: `/home/service/docker-compose/OpsiMate`, Compose name `opsimate`.
Ports3080(UI)/3081(API) bind the Multi LAN address; MCP3181 binds127.0.0.1 only.
No host Docker socket is mounted. Total memory limits1408MiB; initial idle use
about242MiB. Backend512MiB, worker384MiB, frontend128MiB, MCP384MiB (512MiB combined memory+swap).

## Persistence and login

`/home/service/docker-state/opsimate/` is private0700 host storage: `database/`
(SQLite and generated session/encryption keys), `private-keys/`, `config.yml`
(0600 JSON, also valid YAML, containing the random instance API token). Never
commit or print the config. Use SQLite's online backup API and preserve the
generated keys/config with it. Recreating containers does not delete these binds.

The first administrator registers through the UI; later accounts are admin-created.
Email is disabled pending deliberate SMTP setup. Access uses existing private
networks; no public MCP route or default password is introduced.

## Grafana routing

Contact point `OpsiMate - Northlake Alerts` (`opsimate-northlake-alerts`) posts
the standard payload to `/api/v1/alerts/custom/grafana`. The new token is stored
in Grafana's encrypted `authorization_credentials`, scheme Bearer. It is absent
from URLs, extra headers, Git and client configuration. Resolved messages are on.

An additive first route sends every alert to OpsiMate and continues to the
original info→empty and critical→Discord routes. An explicit final Discord route
preserves the original root/default behavior for other severities. Discord's
original contact point and timing settings remain untouched. No inspected rules
override the policy tree with direct receiver settings. OpsiMate wait10s,
interval30s, repeat12h. Policy JSON before/after snapshots are stored here.

## Arcane and Codex

Forgejo main is the source: `opsimate/nl10/compose.yaml`. Sync sibling files too
for `mcp-stdio.cjs`. Link the existing project, avoiding a second runtime. Keep
automatic image pulling/redeployment disabled for deliberate rollouts. Private
config stays outside the project and Git.

Created sync `7191c6c6-e2e3-4a2f-a2c0-a3e8ac79c54b`, linked project
`edf584e2-96bf-4d25-85ed-19237814da12`, on home Multi. Initial sync succeeded
at `ff617ce`; sibling file sync is on, automatic sync is off, pull images is off,
redeploy policy is `never`, pending redeployment is zero. UI and agent-local
database readback verified these settings.

Codex uses SSH stdio: `ssh -T -o BatchMode=yes PVE2-VM202_Internal-Multi-01 docker
exec -u 0 -i opsimate-mcp-1 node /app/northlake/mcp-stdio.cjs`. Forward PROGRAMDATA,
USERPROFILE and SYSTEMROOT in the client environment; startup timeout30s. The
wrapper reads the token inside the container and starts the upstream seven
read-only tools. HTTP MCP uses upstream's unprivileged node account; only the
SSH-started stdio process uses container root (rootless Docker) to read0600
config. No credential is stored in Codex. Reload its MCP connection after saving.

## Deployment verification (2026-12-23)

- Trusted HTTPS UI200, health200 and unauthenticated API401 verified.
- Grafana receiver test succeeded200/24ms; real Grafana alerts appeared too.
- Temporary rule `opsimate-e2e-20261223` fired and resolved through the evaluator,
  policy tree and HTTPS webhook. Same OpsiMate ID `3488f6834cb5d26f` moved from
  firing to resolved. Temporary rule deleted; synthetic resolved history retained.
- Contact-point test `a31c7e97c00ac686` resolved after verification.
- Exact saved Windows Codex entry passed initialize, seven read-only tools and
  authenticated list_dashboards. New native tool discovery requires a reload.
- All four containers running, zero restarts/OOM observations after deployment.
- Personal administrator setup remains a user browser step; SMTP is disabled.

## Recovery

Stop only this Compose project to pause ingestion; Discord routes independently.
Restore `grafana-policy-before.json` to remove the additive policy, then delete
only the OpsiMate contact point if retiring it. Remove the separate Traefik file
to retire the hostname. Preserve SQLite/key/config backups before rollback;
migrations can require matching data restoration. Never run `down -v` as backup.

Upstream source: https://github.com/OpsiMate/OpsiMate/tree/0403a4cd80446464b981ab5fe1397e1049e0168c

## MCP memory incident (2026-12-24)

Grafana's kernel OOM alert correctly identified home Multi; Grafana itself was
not the victim. Kernel records at 16:52/16:58 UTC map to `opsimate-mcp-1`, whose
128MiB cgroup recorded four child-process kills. Docker restart count remained
zero and OOMKilled=false because the HTTP server survived. Each Codex SSH stdio
connection runs another Node process in that same cgroup. A 64MiB per-process
V8 old-space setting does not bound total process RSS or aggregate container use.

MCP now has 384MiB RAM and 512MiB combined RAM+swap, retaining the per-process
heap setting. This provides room for the HTTP server and several stdio clients
without unbounded use on the shared VM. It is not an unlimited concurrency
budget: if clients accumulate, inspect `docker top opsimate-mcp-1` and close
unused client connections before increasing limits again. Check cgroup
`memory.events` (`oom_kill`) as well as container restarts; child kills can leave
container health and restart status unchanged.

Deploy only MCP with `docker compose up -d --no-deps --pull never mcp` after
Arcane sync; backend/worker/frontend and persistent data need no recreation.
Active MCP clients must reconnect after that recreation. Roll back by syncing
the prior Compose revision and recreating only MCP (the prior 128MiB budget can
reproduce the incident). Do not restart the monitoring stack to clear the alert.