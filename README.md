# Northlake Docker Compose

Deployable stacks are organized by application, then location. `nl00` is cloud;
`nl10` is the home site. A further subfolder identifies multiple instances.

## Service placement

This is a site-level map of repository stacks and documented placements, not a
live health check. Supporting containers are grouped with their application.
The catalog was reconciled with Forgejo main on 2026-12-23; site membership does
not imply that every service shares one Docker host or network.

```mermaid
flowchart TB
    northlake["Northlake"]
    northlake --> cloud
    northlake --> home

    subgraph cloud["nl00 - Cloud / Oracle Cloud"]
        direction TB
        cloudEdge["Traefik + error pages + Traefik Manager<br/>CrowdSec bouncer"]
        cloudIdentity["Kanidm / OpenBao / Vaultwarden"]
        cloudOps["Arcane manager / Semaphore + MySQL<br/>Kener + Redis + metrics exporter<br/>GameDig/RDAP probe / Alloy<br/>OCI1"]
        cloudVpn["NetBird server + dashboard + dedicated Traefik<br/>OCI2 / nl00-vm-multi-02"]
        cloudStarter["Forgejo starter - not deployed"]
    end

    subgraph home["nl10 - Home / Proxmox"]
        direction TB
        homeEdge["Traefik + error pages + Manager agent<br/>CrowdSec bouncer / Kanidm + certificate dumper<br/>OAuth2 Proxy + Redis / Alloy (ProxyAuth)"]
        pivPilot["PIV SSH pilot issuer<br/>PVE2 VM201 · private mTLS :9447<br/>systemd · 5h SSH window · credentials + TLS rotation"]
        homeApps["Actual Budget: family, jacob, nicholas<br/>Karakeep + Chrome + Meilisearch<br/>Homelable backend + frontend + MCP (SSH access)<br/>Cloudflare DDNS / Bambuddy"]
        homeDev["Forgejo / Renovate / VaulTLS<br/>Ubuntu Internal / Multi"]
        homeObserve["Grafana + Loki + Prometheus / Alloy (Multi)<br/>Host/VM CPU, RAM, filesystem metrics<br/>CrowdSec engine + AppSec + TLS gateway<br/>CrowdSec observer + control helpers"]
        homeMetrics["Native metrics-only Alloy on PVE1/PVE2<br/>AMP / Fluxer / Stalwart / Jellyfin<br/>Live guest placement from both PVE endpoints"]
        homeAlerts["OpsiMate backend + worker + frontend + MCP<br/>Home Multi / alerts.home.northlake.dev"]
        homeNorthlake["Northlake IAM dashboard + API-only broker<br/>Backups / frigate-archive (Frigate + read-only NAS/PVE feeds)<br/>React + shadcn deployed 2026-12-25<br/>PVE2 VM202 / 10.10.60.200"]
        homeMedia["Frigate - Internal-Multi<br/>Media stored on NAS"]
        homeChat["Fluxer + databases, queues, storage and LiveKit<br/>PVE1 VM302 / 10.10.50.148"]
        homeMail["Stalwart + Bulwark<br/>PVE1 VM303 / 10.10.50.91<br/>Mail blobs on TrueNAS S3; metadata local"]
        homeAgents["Arcane agents - host-local lifecycle"]
        homeUnverified["Parseable - deployment unverified"]
    end

    cloudOps -. Kener availability metrics .-> homeObserve
    homeObserve -->|Correlated alerts| homeAlerts

    classDef inactive fill:#f3f4f6,stroke:#6b7280,stroke-dasharray:5 5,color:#111827
    class cloudStarter,homeUnverified inactive
```

Dashed boxes are undeployed or unverified definitions. Archived templates and
shared source directories are excluded. Arcane's live manager/agents use their
host-local lifecycle; `arcane/nl00/` is a legacy definition. Fluxer belongs to
nl10 even though its repository path has no location suffix. NetBird's dedicated
Traefik is separate from the nl00 shared proxy. CrowdSec's central engine is at
nl10; its bouncers run with both sites' shared Traefik proxies.

When adding, moving, retiring or changing the deployment status of a service,
update this diagram and the Layout table together. Confirm the site/host from
Compose and deployment documentation; label unknown or planned placements.

## Layout

| Application | Variants |
| --- | --- |
| Northlake IAM + API-only broker | [northlake-portal](https://git.home.northlake.dev/nicholas/northlake-portal) (nl10 PVE2 VM202, 10.10.60.200; dashboard.home.northlake.dev; actual shadcn deployed 2026-12-25) |
| Northlake Backups | [frigate-archive](https://git.home.northlake.dev/nicholas/frigate-archive) (same VM202; backups.home.northlake.dev; Frigate and read-only TrueNAS/PVE feeds; actual shadcn deployed 2026-12-25) |
| Actual Budget | `actual-budget/nl10/{family,jacob,nicholas}/` |
| Alloy | `alloy/nl00/`, `alloy/nl10/multi/`, `alloy/nl10/proxyauth/` |
| Kanidm | `kanidm/nl00/`, `kanidm/nl10/` |
| PIV SSH issuer (pilot, nl10) | PVE2 VM201 ProxyAuth · standalone systemd unit, private mTLS port 9447. Service enabled, TLS verified, certificate logins verified on both pilots, fixed five-hour approval verified on both machines. Desktop tray agent uses a fresh PIN for each window and restricts signatures to pinned host keys. No silent SSH renewal. Hourly piv-rotate and piv-reader timers rotate the OpenBao signer and Kanidm reader respectively. Daily piv-tls checks renew the HTTPS chain within ten days of expiry. Windows refreshes the slot 9a client certificate in the user store. Source: openbao-gui/ssh-issuer. Kanidm eligibility + OpenBao user CA. OCI1 / OCI2 are the only staged trusting pilots. |
| NetBird | [netbird/nl00/](netbird/nl00/) (OCI2; existing control plane and dashboard) |
| Traefik | `traefik/nl00/`, `traefik/nl10/` |
| VaulTLS | `vaultls/nl10/` (Ubuntu Internal; mtls.home.northlake.dev) |
| Forgejo | `forgejo/nl10/` (Ubuntu Internal); `forgejo/nl00/` (undeployed starter) |
| Renovate | `renovate/nl10/` (Forgejo pilot; major updates need approval) |
| Arcane manager and agents | [WebUI lifecycle](arcane/README.md); `arcane/nl00/` is a legacy definition |
| Stalwart + Bulwark | `stalwart/nl10/` (PVE1 VM303; private Northlake mail) |
| Bambuddy | `bambuddy/nl10/` (Ubuntu Internal; bambuddy.home.northlake.dev) |
| Homelable + MCP | [homelable/nl10/](homelable/nl10/) (home Multi; MCP enabled, loopback HTTP + SSH stdio) |
| Cloudflare DDNS, Frigate, Karakeep, OAuth2 Proxy | each application’s `nl10/` directory |
| CrowdSec | `crowdsec/nl10/` (central engine/AppSec, host-local observer/control helpers); bouncers in both Traefik variants |
| Grafana, Loki and Prometheus stack | [observability/nl10/](observability/nl10/) (home Multi; private TLS receiver and host/VM dashboard) |
| Native Alloy metrics | PVE1/PVE2, AMP, Fluxer, Stalwart, Jellyfin and OCI2; [deployment/coverage](observability/nl10/README.md); existing container Alloy extended on OCI1/Multi/ProxyAuth |
| OpsiMate | [opsimate/nl10/](opsimate/nl10/) (home Multi; alerts.home.northlake.dev; persistent SQLite, read-only MCP over SSH) |
| GameDig/RDAP probe and Gatus rollback | [gatus/nl00/](gatus/nl00/) (OCI1; active adapter for Kener; Gatus collector stopped and retained for rollback) |
| Kener + Redis + metrics exporter | [kener/nl00/](kener/nl00/) (OCI1; public status.cloud.northlake.dev; Kanidm for management; private metrics feed correlated Grafana alerts to OpsiMate + Discord) |
| OpenBao, Semaphore, Vaultwarden | each application’s `nl00/` directory |
| Parseable | `parseable/nl10/` (no verified current deployment) |
| Shared error-page source | `traefik-error-pages/` |
| Fluxer | [fluxer.gg/](fluxer.gg/) (active; PVE1 VM302, `10.10.50.148`; [chat.home.northlake.dev](https://chat.home.northlake.dev)) |
| Historical templates | `archive/` |

Verified Compose variants declare their deployed project names explicitly, so
leaf directories such as `nl00` do not become a shared default project name.

Keep each deployment's local `.env`, volumes and project name when changing a
repository path. Relative bind mounts remain relative to that variant's Compose
directory. Moving Git source does not authorize moving live data.

## Image pins

The [November 1 inventory](docs/image-inventory-2026-11-01.json) is historical.
The [December 21 audit](docs/versioned-image-policy.md) replaces moving defaults
with verified published versions and manifest digests across active, optional,
archived and undeployed Compose files. Other existing version pins are preserved.
Run `node scripts/check-image-pins.cjs` to check all repository defaults.

Karakeep proposes stable 0.36.0 instead of a newer nightly; Homelable proposes
matching 4.0.0 backend/frontend/MCP images. These are channel changes, not cosmetic
renames. Read the audit's backup
and compatibility requirements before merging. Orca's versioned alias preserves
its existing digest. Fluxer uses individually verified timestamp builds.
Local `northlake/error-pages:1.0.0` builds retain their project version and source.
The anonymous release-notes companion needs no GitHub account or token.

For Forgejo/Renovate, point the repository URL at its new remote and use its
Docker Compose manager with digest updates. Keep both Kanidm replicas in the
same version update and roll them out deliberately. Review major upgrades and
migrations before deployment. The Renovate stack in `renovate/nl10/` runs hourly
with its dedicated Forgejo bot credential. Root `renovate.json` creates patch/minor
and digest update PRs automatically and merges eligible non-major updates. Major
updates require dashboard approval followed by manual review and merge. Arcane
itself uses its WebUI updater and is excluded from Renovate. PR and branch creation have no hourly or concurrency caps.
Updates are grouped by Compose file, with major upgrades kept separate for approval.
Kanidm server replicas remain a shared group across both sites.
Alloy image updates share an `Alloy instances` group across all hosts, overriding
the per-Compose-file grouping. Major updates still require dashboard approval;
host-specific configurations and image pins remain independently deployed.

Major database and persistent-backend updates (including OpenBao and Loki) use
separate review groups and require dashboard approval and manual merging. Eligible
minor, patch and digest changes follow the automatic policy. This repository has
no CI tests, so automatic merges do not wait for tests. Approval only opens a PR;
it does not establish application compatibility or perform a database migration.

Semaphore MySQL stays on 8.4.x LTS. Karakeep Meilisearch stays on its migrated
1.57.x data format. Moving beyond these lines requires an explicit configuration
change, compatibility review, backup and migration plan. Before adding another
database image, check that its package name matches the database rule in
`renovate.json`; names alone cannot establish an application's supported versions.

The desktop bulk merger v1.4 excludes database-review PRs by default. After review,
select them explicitly with `-PrNumbers` and `-AllowDatabase`; `-AllowMajor` alone
does not include database PRs and `-MergeAll` cannot be combined with `-AllowDatabase`.

Enabled Arcane Git syncs track this Forgejo repository's `main` every five minutes.
In the verified installed Arcane 3.3.1, changed Compose files can redeploy running stacks
even when the explicit image-pull/redeploy flags are disabled. Review and merge
with deployment in mind; verify completed deployment jobs and application health.
Automatic non-major merges can therefore lead to deployments through these syncs.

The four monitoring syncs were rechecked on Arcane 3.4.2 on 2026-12-23:
OCI1 Alloy, home Multi Alloy, ProxyAuth Alloy and Grafana/Loki/Prometheus all
track Forgejo main every five minutes, sync sibling files and redeploy when
running (`redeploy_policy=running`). Publish reviewed source before live edits
and preserve ignored metrics credentials/TLS files during directory sync.

## Arcane path migration

Configured GitOps source paths move to:

| Project | Repository Compose path |
| --- | --- |
| Vaultwarden | `vaultwarden/nl00/docker-compose.yaml` |
| KanIDM | `kanidm/nl00/docker-compose.yaml` |
| OpenBao | `openbao/nl00/docker-compose.yaml` |
| Semaphore | `semaphore/nl00/compose.yaml` |
| Traefik | `traefik/nl00/compose.yaml` |
| Alloy (cloud manager) | `alloy/nl00/compose.yaml` |
| Alloy (home Multi / ProxyAuth) | `alloy/nl10/multi/compose.yaml`, `alloy/nl10/proxyauth/compose.yaml` |
| Grafana / Loki / Prometheus | `observability/nl10/compose.yaml` |
| Fluxer (PVE1 VM302) | `fluxer.gg/docker-compose.yaml` |
| NetBird (OCI2) | `netbird/nl00/compose.yaml` |

The existing runtime project destinations and secrets stay in place. The explicit
GitOps image-pull/redeploy flags are disabled, but changed-file deployment behavior
still applies as described above. Other manually managed projects should select
their corresponding source path when next imported or migrated.

OpenBao uses Raft storage in the runtime `./raft-data` bind directory. The original
legacy `./data` directory is retained for recovery and is not the active backend.
Raft migration preserves the existing vault and unseal keys. Following a restart,
unseal through the existing UI with the required two of three keys; never initialize
a replacement vault to work around a sealed status. Restoring old file storage
requires a compatible pre-2.7 engine and the preserved source/backup; it is not a
supported backend for the configured 2.7 image.

## Rootless Docker on nl00

The reproducible settings are stored under `rootless-docker/nl00/`.

- Install `daemon.json` as `/home/docker-secure/.config/docker/daemon.json`.
- Install `docker.service.d/override.conf` as
  `/home/docker-secure/.config/systemd/user/docker.service.d/override.conf`.
- Review availability impact before running `systemctl --user daemon-reload`
  and restarting Docker.

The `slirp4netns` port driver is intentional. On this host, RootlessKit's
`builtin` driver presented Docker gateway addresses to Traefik despite disabling
the userland proxy. `slirp4netns` preserves real client addresses so private-route
allowlists remain effective. HTTP/3 and UDP 443 remain disabled.
