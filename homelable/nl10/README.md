# Homelable on nl10

Based on the upstream [compose example](https://github.com/Pouzor/homelable/blob/main/docker-compose.yml), using its [prebuilt images](https://github.com/Pouzor/homelable/blob/main/docker-compose.prebuilt.yml) so this folder deploys without a source checkout. See upstream [installation instructions](https://github.com/Pouzor/homelable/blob/main/INSTALLATION.md).

## Configure and start

Copy `.env.example` to `.env`, then configure:

| Variable | Value |
| --- | --- |
| `SECRET_KEY` | A fresh random secret, at least 32 bytes; `openssl rand -hex 32` works. |
| `OIDC_CLIENT_SECRET` | Retrieve from Kanidm using the command below; retain single quotes around the value. |
| `SCANNER_RANGES` | JSON list of intended LAN CIDRs. The template has no targets. |
| `HOMELABLE_BIND_IP` | Interface reachable from the reverse proxy; defaults to all IPv4 interfaces. |
| `HOMELABLE_PORT` | Unused host port; defaults to `3010` to avoid Karakeep's `3000`. |

The remaining OIDC values are preconfigured for `https://homelable.home.northlake.dev` and client `homelable` at `https://idm.northlake.dev`.

Retrieve the already-created confidential client's secret locally:

```powershell
kanidm -H https://idm.northlake.dev -D idm_admin system oauth2 show-basic-secret homelable
```

From this folder on the Docker host:

```sh
docker compose config --quiet
docker compose pull
docker compose up -d
```

Configure LAN DNS and a Traefik Manager HTTPS route for `homelable.home.northlake.dev` to `http://<Docker-host-LAN-IP>:3010`. Traefik runs on the separate ProxyAuth host; it cannot use this stack's Docker service names. Forward the entire path, including `/api/` and WebSockets. Use Kanidm's built-in OIDC login. The route and DNS must be configured before testing browser login.

The backend and SQLite database have no published ports. Back up the `backend_data` volume, including uploads. Docker bridge networking supports routed scans but cannot discover LAN MAC addresses. No scans are run by this repository setup.

Backend, frontend and optional MCP are pinned to the published 4.0.0 release with individual manifest digests. Edit the Compose references together; the old `HOMELABLE_VERSION` override is no longer used. This change switches from main builds to release images. Back up application data and review [the image policy](../../docs/versioned-image-policy.md) before merging or deploying.

## Kanidm access

Membership flows from the existing Northlake groups into the app groups:

```text
homelable_users
  member: northlake_family_users
homelable_admins
  member: northlake_admins
```

This means family users inherit `homelable_users`, and Northlake admins inherit `homelable_admins`. Do not add the app groups as members of the Northlake groups: that reverses inheritance and can grant unrelated Northlake access.

Both app groups have `openid profile email` scope maps on client `homelable`. The landing URL is `https://homelable.home.northlake.dev`; the exact registered callback is `https://homelable.home.northlake.dev/api/v1/auth/oidc/callback`. PKCE remains enabled and strict redirect matching is enabled.

The current upstream app has no separate OIDC user/admin role enforcement. Both groups can sign in with the same application permissions; the groups preserve distinct membership for future role support.

## MCP connection

Enabled and functionally verified on home Multi on 2026-12-23 using the pinned
4.0.0 image. The private deployment `.env` sets `COMPOSE_PROFILES=mcp` so subsequent
Compose/Arcane reconciliation retains the service, and `MCP_BIND_IP=127.0.0.1`.
`MCP_API_KEY` and `MCP_SERVICE_KEY` are independent random secrets in that file;
the backend must be recreated to load `MCP_SERVICE_KEY` when first enabling it.
Never commit these values. The HTTP endpoint `/mcp/` requires `X-API-Key` and
port 8001 remains loopback-only. `/health` is unauthenticated.

Codex uses SSH stdio, requiring no local HTTP tunnel or client-side API key.
Install [mcp-stdio.py](mcp-stdio.py) on the Docker host at
`/home/service/.local/share/homelable-mcp/stdio.py`. It starts the image's own
registered MCP tools in a separate `docker exec -i` process, including the normal
backend client lifecycle. The container supplies its backend service credential.
SSH host-key verification and existing key authentication remain enabled.
The SSH account requires access to Docker.

The Windows Codex configuration is:

```toml
[mcp_servers.homelable]
command = 'C:\Windows\System32\OpenSSH\ssh.exe'
args = ['-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', 'PVE2-VM202_Internal-Multi-01', 'python3 /home/service/.local/share/homelable-mcp/stdio.py']
env_vars = ['PROGRAMDATA']
startup_timeout_sec = 30
tool_timeout_sec = 60
enabled = true
```

`PROGRAMDATA` forwarding is required for Windows OpenSSH to start correctly with
a reduced MCP process environment. Restart the client/server connection to load
a newly added entry. Validation discovered 60 tools and passed a design read plus
create/update/read/delete of a temporary document, with deletion confirmed.
Existing diagrams and documents were preserved; no discovery scans were started.

Recovery: the pre-change `.env`, Compose file and consistent SQLite backup are
private on-host under
`/home/service/.local/state/homelable-mcp/backups/20261223T185648Z`.
To disable this connection, disable/remove the Codex `homelable` entry, remove
`mcp` from private `COMPOSE_PROFILES`, and explicitly stop/remove only the MCP
service. Restoring the backed-up `.env` and recreating the backend removes its
MCP credential. Restore the database only if data recovery is actually needed.
