# Northlake Gatus — OCI1

Gatus replaces the manually managed OCI1 Uptime Kuma project at
`/home/docker-secure/docker-compose/gatus`. All 18 original monitors retain the
OCI1 monitoring location: 17 HTTP checks and the Minecraft GameDig check.
Three additional checks preserve the 21/14/7-day domain-expiry thresholds.
`kuma-monitor-inventory.json` is the sanitized migration inventory, not a secret
backup. Configure checks in `config/config.yaml`.

**https://status.cloud.northlake.dev/** is served by [Kener](../../kener/nl00/).
Gatus is stopped and retained under the `rollback` profile; its adapter serves Kener.
The old `/status/all` path and `gatus.cloud.northlake.dev` host redirect to
Kener. Kener's exporter preserves the existing availability series labels.

Start the adapter:

```sh
docker compose up -d --build
```

To run Gatus again, use `docker compose --profile rollback up -d`. Routing and
Alloy must be switched deliberately; see the [Kener rollback steps](../../kener/nl00/).

The stack is manually managed/discovered by Arcane through its project directory
and Compose labels. No automatic GitOps deployment was created. Kanidm client
secrets and the cookie secret are host-local; never commit `.env`. The active
Discord webhook is stored encrypted in Grafana's contact point, not in Gatus
or Git. SQLite history is persisted under `./data/gatus.db` and
survives container recreation. Monitoring inherited the live Kuma host's split
DNS; the old Git Kuma definition's explicit DNS list differed from deployment.

The former Gatus Kanidm gate is retained in `console.compose.yaml` behind the
explicit `auth` profile. It is not running. For a rollback to Gatus with OIDC,
starting the gate requires
`docker compose -f compose.yaml -f console.compose.yaml --profile rollback --profile auth up -d`
and deliberately routing the Traefik status service to `gatus-auth:4180`.
Its client is `gatus`, restricted to `northlake_admins`, with PKCE S256 and callback
`https://status.cloud.northlake.dev/oauth2/callback`.

Group names and history are unchanged. The installed frontend sorts groups
alphabetically; it has no configurable group order. `Domain Registration` retains
its original name and position, rather than being renamed solely for sorting.
Upstream [group-ordering issue553](https://github.com/TwiN/gatus/issues/553)
remains open as of2026-12-24. The request to open-source the managed admin UI,
[issue987](https://github.com/TwiN/gatus/issues/987), is closed as not planned.

## Protocol and notification mapping

- HTTP intervals, timeouts, TLS-ignore settings, redirect behavior and accepted
  response codes match the inspected Kuma configuration. Frigate accepts
  200–299, 301 and 302; all other HTTP checks require 200–299. HTTP403 is a
  failure. Gatus follows up to its built-in redirect limit (10); Frigate ignores
  redirects, matching Kuma's zero-redirect configuration.
- GameDig 5.3.3 queries Minecraft with the original target/port and
  `givenPortOnly: false`. The fixed-target HTTP adapter returns200 only when
  GameDig succeeds; connection/query failure returns503. This preserves a
  game-protocol check rather than replacing it with a TCP handshake.
- The RDAP adapter retrieves the `.dev` registry expiration for `northlake.dev`
  and caches valid registration data for six hours. Missing/invalid expiration
  or failed retrieval returns503. Native Gatus WHOIS returned an invalid
  duration for this domain during testing. Domain threshold notifications are
  consolidated by domain, rather than repeated for each URL on that domain.
- Direct Gatus Discord sends are disabled. All21 checks now use the centralized
  notification flow below, replacing the original seven-monitor Discord subset.
  Grafana requires2m of failure, then a30s notification grouping wait; check
  scheduling, request duration and scrape/evaluation intervals add latency.
- Alloy scrapes privately at `gatus:8080/metrics` and reuses its authenticated
  Prometheus remote_write. No metrics are exposed through public Traefik.
- Grafana routes `source=gatus` to **OpsiMate - Northlake Alerts** and
  **Discord - Gatus Status**. Grouping uses rule and endpoint key, with12h repeat
  notifications and recovery delivery enabled. Coverage alerts require all18
  original Kuma monitor IDs. Gatus rules have no direct receiver override.
  The old `svc-uptime-down` and `svc-uptime-stale` rules were deleted, with their
  original configurations saved in `grafana/retired-kuma-rules.json`. The shared
  journal-based service-health collector remains for other services; its Kuma
  flag and container input are disabled. Historical Kuma evidence is no longer
  the authoritative availability source.

## Availability correlation

```mermaid
flowchart LR
  G[Gatus checks on OCI1] --> A[Alloy / Prometheus at home]
  A --> R[Grafana rules and same-service inhibition]
  C[Container health through Loki] --> R
  R --> O[OpsiMate incidents]
  R --> D[Discord notifications]
```

`grafana/notification-policies.json` records the complete policy snapshot, including
unchanged routes for other services. Merge deliberately if those routes evolve;
do not blindly overwrite a newer live tree. Contact-point credentials are omitted.
`grafana/inhibition.json` is the native Grafana13 inhibition resource.
`grafana/container-rule.json` records the updated shared container rule; its prior
configuration is retained alongside it for manual rollback. `rules.json` retains
the MCP rule-create schema for the two Gatus rules.

A firing Gatus availability alert suppresses container-health notifications only
when both `target_host` and `service_id` match and neither source value is empty.
The probe's `host` label identifies OCI1 and must never be used as the target host.
Verified mappings are Frigate on home Multi, Kanidm on OCI1, Grafana on home Multi,
and Semaphore on OCI1 (both `semaphore-semaphore-1` and `semaphore-mysql-1`). The
container rule preserves original host/resource evidence and waits5m; endpoint
alerts wait2m and hold firing for2m through recovery to reduce notification races.

During a matching web outage the container alert remains visible in Grafana but
its Discord/OpsiMate notification is inhibited. A container failure while the
website remains healthy still notifies after5m. Unknown mappings, different
services/hosts, and independent log/OOM/security alerts remain independent.
Inhibition prevents notifications; it does not merge two existing OpsiMate
incidents or guarantee causality. A late website failure after a container alert
has already notified can still produce two incidents. OpsiMate deduplicates
repeated updates with the same Grafana fingerprint, not arbitrary related alerts.

Gatus is in OCI, while Prometheus, Grafana and OpsiMate are at home. A total home
site/connectivity failure can therefore interrupt this central notification path.
An independent external heartbeat is a recommended follow-up, not deployed here.
The Grafana website check cannot reliably report Grafana's own complete outage
through Grafana itself.

To undo this routing change, restore the previous container rule, remove the
inhibition resource, restore the prior policy tree and Gatus direct notifications
from Git history/private backup. Private OCI1 backup:
`/home/docker-secure/backups/gatus-alerts-20261225T035246Z`.
Review other policy changes first; keep credentials out of source control.

Validated2026-12-24: Discord test delivered successfully; a silent four-alert
Grafana fixture showed only the same-host/same-service container target inhibited.
Different-host and different-service targets remained active. Temporary rules and
route were removed. All21 metrics/status checks remain present, and the three
known outages arrived through the new OpsiMate route. Three superseded pre-label
fingerprints were moved to the resolved archive after confirming their replacement
incidents; the actual services remain unavailable. No production service was
stopped to test correlation.

## Validation and limitations

Adapter tests cover game success/failure, fixed routing and valid/missing RDAP
expiration. Run `docker compose run --rm --no-deps game-probe npm test`.
`python3 validate-status-conditions.py` exercises16 real status-code cases using
the pinned Gatus image and removes its own temporary containers afterward.
The GameDig dependency remains5.3.3; the XML-parser override5.12.2 fixes the
dependency audit findings without changing the Minecraft protocol implementation.

Kuma's event/history database is not imported into Gatus: it remains intact in
the private backup. Its live project was removed at the user's request after
validation. Production Gatus starts fresh;
early trial history was separately archived after validation. Kuma grouping,
monitor names and hidden URLs are preserved; application-specific themes,
incident feeds and status-page asset URLs are not equivalent across products.

At migration, PVE1, AMP and Minecraft were unavailable/retrying from OCI1;
these are visible upstream failures, not omitted checks. PVE2 was intermittent
in Kuma while Gatus could reach it. Offline Arcane agents/SSH on AMP, Fluxer and
Stalwart prevented ruling out additional Kuma installations there. OCI2 was
checked using its actual rootless socket `/run/user/1002/docker.sock`; it has
NetBird and the Arcane agent, with no Kuma container. OCI1 was the only verified
Kuma deployment.

## Backup and manual rollback

Private, mode-restricted backup directory on OCI1:
`/home/docker-secure/backups/kuma-gatus-20261225T030435Z`.
It contains a consistent, integrity-checked `kuma-final.db`, supporting
configuration/assets, pre-change Traefik/Alloy configuration, the original shared
health collector configuration and archived Gatus trial history. The complete
retired project is in `kuma-retired-project.tgz`, read-verified with a SHA256
sidecar. The live Kuma directory/data, container and image are removed. No Kuma
volumes remain. The shared `uptime-net` is still required by Gatus and Traefik.

To recover Kuma, first verify the archive checksum and inspect its members, then
restore its `uptime-kuma/` directory beneath `/home/docker-secure/docker-compose`.
The archived Compose requires the explicit `rollback` profile. Restore the final
consistent SQLite snapshot as `data/kuma.db` while Kuma is stopped, excluding the
archived WAL/SHM files when using that standalone snapshot. Review ownership for
the rootless container and pin/pull a compatible Kuma 2 image before starting.
Do not overwrite Gatus data. The original container/image are no longer cached.

Before routing back, stop Gatus notifications, restore the saved Traefik
`dynamic_config.yml` and remove the migration's `gatus-auth.yml` routing file.
Pause the two Grafana Gatus rules, recreate the old Kuma rules from
`grafana/retired-kuma-rules.json` and restore the original collector configuration
only when Kuma is running again. Validate `/status/all`, fresh heartbeats and
notification mappings. Git history retains the removed Kuma definition; no
active Kuma deployment source remains. Recovery is manual.
