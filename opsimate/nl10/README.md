# OpsiMate at Northlake

Home Multi (`PVE2-VM202_Internal-Multi-01`, `10.10.60.200`) runs OpsiMate
0.1.11: backend, worker, frontend and read-only MCP. Release digests are pinned;
their APP_COMMIT matches upstream `0403a4c`.
Private URL: https://alerts.home.northlake.dev. Existing wildcard DNS points to
ProxyAuth; `../../traefik/nl10/config/opsimate.yml` routes UI and API separately
with trusted TLS and the existing `private-net` middleware.

Runtime project: `/home/service/docker-compose/OpsiMate`, Compose name `opsimate`.
Ports3080(UI)/3081(API) bind the Multi LAN address; MCP3181 binds127.0.0.1 only.
No host Docker socket is mounted. Total memory limits1152MiB; initial idle use
about242MiB. Backend512MiB, worker384MiB, frontend128MiB, MCP128MiB.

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

Codex uses SSH stdio: `ssh -T -o BatchMode=yes PVE2-VM202_Internal-Multi-01 docker
exec -u 0 -i opsimate-mcp-1 node /app/northlake/mcp-stdio.cjs`. Forward PROGRAMDATA,
USERPROFILE and SYSTEMROOT in the client environment; startup timeout30s. The
wrapper reads the token inside the container and starts the upstream seven
read-only tools. HTTP MCP uses upstream's unprivileged node account; only the
SSH-started stdio process uses container root (rootless Docker) to read0600
config. No credential is stored in Codex. Reload its MCP connection after saving.

## Recovery

Stop only this Compose project to pause ingestion; Discord routes independently.
Restore `grafana-policy-before.json` to remove the additive policy, then delete
only the OpsiMate contact point if retiring it. Remove the separate Traefik file
to retire the hostname. Preserve SQLite/key/config backups before rollback;
migrations can require matching data restoration. Never run `down -v` as backup.

Upstream source: https://github.com/OpsiMate/OpsiMate/tree/0403a4cd80446464b981ab5fe1397e1049e0168c
