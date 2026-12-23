# Northlake CrowdSec

Central Security Engine and AppSec run on the same NL10 Multi VM as Grafana/Loki (`10.10.60.200`). Only the CrowdSec bouncer plugin runs on the NL00 and NL10 Traefik VMs. Versions are pinned: CrowdSec 1.8.3, plugin 1.8.5, Traefik 3.8.3; the small Caddy TLS frontend is also pinned by digest.

## Data flow and access

- Existing Alloy collectors ship Traefik JSON stdout to Loki. The engine tails only the two Traefik host streams over the existing local `grafanaloki_default` Docker network. The Loki datasource starts at now, not with a historical replay.
- Each bouncer downloads central IP decisions every 30 seconds and sends HTTP requests, after Traefik terminates HTTPS, to central AppSec for inspection. This is server-side request inspection, not client TLS interception. Response bodies are not inspected.
- Bouncer-to-central transport uses verified HTTPS at `10.10.60.200:8443`, a private CA and a unique API key per site. The gateway permits the observed proxy sources `10.0.0.154` and `10.10.50.100`, plus the central host for diagnostics. It is not bound to a public interface. LAPI and AppSec have no directly published ports.
- Caddy forwards `/appsec/` to AppSec and other API paths to LAPI. It mounts only its server leaf certificate/key; the CA private key stays on the central host.
- No broad private-client bypass is configured in the bouncers. Stock CrowdSec parser allowlists prevent ordinary private-source automation from generating behavioral bans. Forwarded headers are not accepted from arbitrary clients.

## Availability and inspection scope

Fail open is intentional: `crowdsecAppsecFailureBlock: false`, `crowdsecAppsecUnreachableBlock: false`, `updateMaxFailure: -1`, and `streamStartupBlock: false`. If inspection fails, requests continue uninspected. Bouncers may still enforce cached IP decisions while central refresh is unavailable. With a slow/unreachable inspector a request may wait up to the configured 10-second inspection timeout. Plugin load/configuration errors are different from an inspector outage and still require fixing.

AppSec inspects request headers/URI and up to the first 1 MiB of request bodies; the remaining body is forwarded. Installed rules include CrowdSec generic protection and virtual patches, without the larger OWASP CRS collection or third-party CAPTCHA services. A small local config puts CrowdSec's harmless test rule in-band at `/crowdsec-test-NtktlJHV4TfBSK3wvlhiOBnl` for repeatable blocking validation. Unsupported long-lived request streams may need narrow host/path exceptions if introduced later; none were added during this deployment.

## Privacy

Signal sharing, usage-metric export, console management, manual/custom/tainted sharing and alert-context sharing are disabled. Bouncer usage-metric reporting is disabled. Prometheus metrics stay on container loopback; CrowdSec data retention is 7 days/5,000 alerts. CrowdSec still contacts its Central API to authenticate and download the community blocklist, and upstream sources for rule updates. This necessarily discloses connection IP and engine/scenario information; it does not mean zero vendor contact. No Console account enrollment or paid subscriptions were added. The community tier/count can change; 15,000 CAPI decisions were observed at deployment.

Traefik retains client IP, sanitized path and User-Agent for local analysis. Other request headers are dropped and all query-parameter values are dropped. Credentials, cookies and raw request bodies are not deliberately written to access logs or this repository. Decrypted request prefixes are processed by local AppSec, not sent to CrowdSec's cloud.

## Runtime paths and secrets

- Central Compose: `/home/service/docker-compose/CrowdSec/compose.yaml`; state, TLS material and bouncer credentials: `/home/service/docker-state/crowdsec/`.
- NL00 Compose: `/home/docker-secure/docker-compose/Traefik/compose.yaml`; NL10 Compose: `/home/service/docker-compose/NL10-Traefik/docker-compose.yml`.
- Each proxy mounts its host `docker-state/crowdsec/bouncer.key` read-only. Keys were generated remotely and transferred over SSH without printing or saving them on the workstation. Public CA certificates in dynamic YAML are trust material, not private keys. Runtime secret files must not be committed.
- The central TLS leaf certificate expires March 26, 2029 UTC. Renew it with the retained private CA, then recreate only `crowdsec-tls`; bouncer trust stays valid when the CA is unchanged. No recurring renewal job was added.

## Validation and recovery

Normal HTTPS responses remained Vaultwarden 200 and Frigate 302. Both bouncers returned 403 for the harmless AppSec verification path. A dedicated disposable Docker client changed from 200 to 403 after a temporary two-minute IP ban, including with a spoofed forwarded header; the ban/container were removed afterward. Stopping only the central TLS gateway confirmed normal traffic continued, then restarting restored inspection.

Central checks: `docker exec crowdsec cscli metrics show acquisition appsec`; `docker exec crowdsec cscli lapi status`. Use `cscli capi status` only as a diagnostic, not a frequent health check. Local API health is the configured container health check. To stop inspection centrally, stop the CrowdSec stack; proxies intentionally fail open. Re-enable it with `docker compose -f /home/service/docker-compose/CrowdSec/compose.yaml up -d`.

Pre-change backups are retained on each proxy:

- NL00: `/home/docker-secure/.codex-backups/crowdsec-20261222T194556Z/`
- NL10: `/home/service/.codex-backups/crowdsec-20261222T195518Z/`

For a full proxy rollback, restore that site's backed-up Compose file, remove only the newly added `docker-state/traefik/dynamic/crowdsec.yml`, and recreate only the `traefik` service with `docker compose ... up -d --no-deps traefik`. Do not replace other Manager-owned dynamic files or restart unrelated services.

## Observer memory and source lifecycle

The existing `crowdsec-observer` monitoring helper runs alongside the central
engine on NL10 Multi. It reads CrowdSec's SQLite database and metrics, retains
normalized history in its own volume, and serves authenticated read-only data to
Grafana. Its separate 128 MiB memory limit does not limit the CrowdSec engine.
The existing `crowdsec-control` companion is separate from this observer repair.

The observer source is now versioned at `nl10/monitoring/observer.py`; its existing
host-local Compose service and credentials have not been adopted into the base
repository Compose definition. Do not deploy the base definition over that live
stack expecting it to reproduce its extra observer/control services or routes.

The 2026-12-23 OOM investigation reproduced native SQLite memory retention:
`with sqlite3.connect(...)` commits/rolls back but does not close the connection.
Deferred garbage collection let native page caches accumulate until the
observer's 128 MiB cgroup limit was reached. Both database helpers now explicitly
close connections in `finally`, including error paths. The limit, source database
read-only access, history schema/retention and authentication stay unchanged.
See the [Python SQLite connection documentation](https://docs.python.org/3.13/library/sqlite3.html#how-to-use-the-connection-context-manager).

Regression validation uses temporary synthetic data, including 16,908 decisions,
repeated collection/dashboard reads with cyclic GC disabled, and transaction
commit/rollback checks:

```sh
python3 nl10/monitoring/test_observer.py
```

For this host-local deployment, first back up the mounted source at
`/home/service/docker-compose/CrowdSec/monitoring/observer.py`. Copy the reviewed
replacement into that existing file **in place**, preserving its inode because
the running container has a single-file bind mount. Restart only
`crowdsec-observer`; do not recreate the engine or run a whole-stack update.
Verify authenticated `/health` and dashboard endpoints, current collection time,
observer memory/restart counts, and continuing LAPI/AppSec health. For rollback,
restore the backed-up source in place and restart only the observer. Its named
history volume, token file, and CrowdSec state must remain intact.

Runtime `.env`, certificates and keys are never included in Git.
