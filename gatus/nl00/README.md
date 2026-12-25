# Northlake Gatus — OCI1

Gatus replaces the manually managed OCI1 Uptime Kuma project at
`/home/docker-secure/docker-compose/gatus`. All 18 original monitors retain the
OCI1 monitoring location: 17 HTTP checks and the Minecraft GameDig check.
Three additional checks preserve the 21/14/7-day domain-expiry thresholds.
`kuma-monitor-inventory.json` is the sanitized migration inventory, not a secret
backup. Configure checks in `config/config.yaml`.

The primary dashboard is **https://status.cloud.northlake.dev/** and is public.
At the user's request, Traefik routes directly to Gatus and the OIDC proxy is
disabled. Anonymous dashboard and status API requests return200; `/metrics`
remains blocked at the ingress. The old `/status/all` path and temporary
`gatus.cloud.northlake.dev` host redirect to the primary dashboard. Gatus has no
configuration-editing UI; Git YAML remains the configuration source.

Start the public deployment, with its private Discord `.env` populated:

```sh
docker compose up -d --build
```

The stack is manually managed/discovered by Arcane through its project directory
and Compose labels. No automatic GitOps deployment was created. Kanidm client
secrets, the existing Discord webhook and the cookie secret are host-local;
never commit `.env`. SQLite history is persisted under `./data/gatus.db` and
survives container recreation. Monitoring inherited the live Kuma host's split
DNS; the old Git Kuma definition's explicit DNS list differed from deployment.

The optional Kanidm gate is retained in `console.compose.yaml` behind the
explicit `auth` profile, with its client registration and secrets retained for
later use. It is not running. Re-enabling requires
`docker compose -f compose.yaml -f console.compose.yaml --profile auth up -d`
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
- Discord is enabled for original Kuma IDs1–7 only (Frigate, both Proxmox nodes,
  Kanidm, NetBird, Jellyfin and Arcane). Failure thresholds are `maxretries + 1`,
  recovery threshold1; Frigate keeps its30-minute reminder. Gatus intervals
  include request duration differently from Kuma, so exact retry timing differs.
- Alloy scrapes privately at `gatus:8080/metrics` and reuses its authenticated
  Prometheus remote_write. No metrics are exposed through public Traefik.
- Grafana rules send endpoint failures and collector/coverage loss to the
  existing **OpsiMate - Northlake Alerts** receiver. They bypass the inherited
  Discord branch because the original Discord selections are handled by Gatus.
  This adds centralized visibility for all21 checks without duplicate Discord
  notifications. Coverage alerts require all18 original Kuma monitor IDs.
  The old `svc-uptime-down` and `svc-uptime-stale` rules were deleted, with their
  original configurations saved in `grafana/retired-kuma-rules.json`. The shared
  journal-based service-health collector remains for other services; its Kuma
  flag and container input are disabled. Historical Kuma evidence is no longer
  the authoritative availability source.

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
