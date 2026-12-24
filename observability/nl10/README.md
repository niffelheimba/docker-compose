# Northlake resource metrics

Prometheus is colocated with Grafana/Loki on home Multi (`10.10.60.200`, rootless
Docker project `grafanaloki`). Open [Host & VM Resources](https://grafana.home.northlake.dev/d/northlake-host-resources).
Loki remains the default datasource; its configuration, volume and logging
pipelines are preserved.

## Coverage and accounting

Ten enrolled systems: PVE1/PVE2, six ordinary home Linux VMs (Multi, ProxyAuth,
AMP, Fluxer, Stalwart, Jellyfin), and OCI1/OCI2. Existing container Alloy is
extended on OCI1/Multi/ProxyAuth. Seven others run metrics-only native Alloy1.23.0
as `northlake-alloy.service`, with256MiB memory/25%CPU limits. The Ansible
repository contains the installers, explicit metrics inventory and playbook.
No OS package upgrade, reboot or guest lifecycle operation is required.

All15PVEguests are inventoried, including TrueNAS/HAOS appliances, four running
LXC and three stopped development/PicPeak guests. These are not given ordinary
Linux guest collectors in this rollout. LXC kernel/cgroup denominators differ;
missing OS metrics are unknown, never fabricated zero. No history is backfilled.

Both independent PVE servers call themselves `pve` and reuse VMIDs. Native PVE
collectors query their local API every30seconds through `northlake-placement.timer`.
Stable endpoint aliases PVE1/PVE2 distinguish them. Guest names are stable join
keys. Duplicate active names are withheld; API failures empty placement; timestamps
older than90seconds are rejected. Recording rules attach the parent at observation
time, preserving historical placement. Renames require updating the guest's Alloy
identity. Discovery never installs agents on new guests automatically.

- CPU:1 minus average logical-core idle rate over5minutes, then averaged over
  available30-second observations in the selected range. Each system has its
  own denominator. Physical CPU/RAM already include guest activity and overhead;
  physical and guest values are never added.
- RAM:`1 - MemAvailable/MemTotal`; reclaimable cache is available. This differs
  from PVE allocation/balloon figures.
- Filesystem fullness:`1 - sum(available)/sum(capacity)` per system, then a time
  average of that capacity-weighted ratio. Local ext/xfs/btrfs/zfs only; pseudo
  filesystems, container layers and NFS/CIFS are excluded. Bind mounts are reduced
  by device. Reserved space counts as unavailable. Missing observations are omitted.
- PVE backing pools are a separate table: LVM-thin physical data allocation,
  LVM logical extent allocation, dir/NFS filesystem usage. `local` can alias the
  root filesystem; shared NFS appears once per reporting PVE node. Never sum
  storage IDs across hosts or combine backing pools with guest filesystem totals.
  TrueNAS mail blobs/media are not counted as guest-local capacity. Review shared
  capacity before adding ZFS datasets/subvolumes; device dedup alone cannot prove
  that separate ZFS datasets represent independent physical storage.

## Security and persistence

Prometheus3.13.7 is digest-pinned, binds only `10.10.60.200:9090`, and requires
TLS/private-CA validation plus separately generated basic-auth credentials per
collector and Grafana. No public ingress route, HTTP lifecycle or admin API is
enabled. OCI uses the existing private route. Grafana uses Docker DNS `prometheus`.
Collector debug UIs are unpublished/loopback-only.

Prometheus runs as root inside the existing rootless daemon, allowing owner-only
TLS keys; all capabilities are dropped. The installer initializes only its new
data-volume root to that runtime UID. Retention is14days/4GiB with1GiB RAM/1CPU
limits. WAL/head overhead is additional; monitor host free space. The volume is
`grafanaloki_prometheus-data`.

These ignored on-host files must survive Git/Arcane directory synchronization:

- `.env.metrics`: Grafana password and public CA environment values.
- `config/prometheus/web.yml`: bcrypt hashes/TLS paths.
- `config/prometheus/tls/`: server key/certificate and public CA.
- `~/.local/state/northlake-metrics/credentials.json`: private rollout/recovery
  bundle; `ca.key` beside it is outside the mounted configuration tree.
- Existing Alloy: `config/metrics-secrets/{ca.crt,remote.password}`.
- Native Alloy: `/etc/northlake-alloy/{config.alloy,ca.crt,remote.password}`.

The server certificate lasts365days; renew it with the retained private CA before
expiry and reload/restart Prometheus deliberately. Never commit private files or
enable sync pruning that deletes them.

## Deployment and checks

Retain existing runtime paths/project names/volumes:
`/home/service/docker-compose/Grafana___Loki`, home
`/home/service/docker-compose/Alloy`, OCI1
`/home/docker-secure/docker-compose/Alloy`.

Inspect active Arcane syncs before changing files. Publish reviewed source to the
configured repository/branch before restoring deployment files: an old source can
remove Prometheus or Alloy's metrics block. Preserve ignored local secrets during
directory sync. This rollout uses the existing Forgejo main for Compose and the
existing GitHub main for Ansible. No new repository remote is created.

`install-metrics.py` receives JSON stdin: reviewed relative-path `files`,
`baseline_compose`, pinned `image`, canonical collector `usernames`. It validates
a private Grafana SQLite backup, saves touched files, creates missing secrets/TLS,
checks Prometheus/Compose and starts only Prometheus/Grafana. The baseline must be
reviewed, not copied blindly from an unknown current deployment. Initial agent
rollout used existing SSH and QEMU guest-agent stdin, without credentials in
command arguments. The Ansible playbook is the repeatable native deployment path;
its execution/SSH prerequisites are separate from the initial QEMU rollout.

For config-only edits, validate then write existing bind files in place and send
SIGHUP to Prometheus/Alloy. Compose does not detect bind-file content changes.
Grafana file provisioning refreshes the dashboard. Preserve complete logging
bodies, image versions, journal/socket mounts and existing Alloy data volumes.

Checks: `promtool check config`, `check rules`, and `test rules rules.test.yml`;
placement unit tests; all dashboard query families; ten fresh collectors and ten
CPU/RAM/filesystem series; two fresh placement sources;15guest rows; zero failed
unix collectors; recent existing Docker/journal/UniFi Loki ingestion. Unauthenticated
receiver requests must return401. Inspect repeated host rows in Edge after sign-in.

## Recovery

Resource alerts and the reviewed 38-rule Grafana severity policy are documented
in [grafana/alerts](grafana/alerts/README.md). CPU, RAM and each local
filesystem/thin-data pool use >=90% for15minutes; kernel OOM kills are immediate.
The API snapshot is applied separately from Compose dashboard provisioning.

Original private central backup:
`~/.local/state/northlake-metrics/backups/20261224T021555Z` (Compose and validated
Grafana database); later pre-operation snapshots are alongside it. Per-Alloy
`.metrics-backups/` first pre-metrics snapshots: Multi `20261224T021856Z`,
ProxyAuth `20261224T021918Z`, OCI1 `20261224T021940Z`. Native pre-existing files,
if any, are retained under `/var/backups/northlake-metrics`.

To reverse metrics, reconcile the deployment source first; stop only Prometheus,
native metrics services and placement timers; restore reviewed Alloy source and
recreate/reload only Alloy; restore Grafana's previous mounts/environment and
recreate only Grafana. Preserve Loki/all volumes. Do not overwrite the Grafana
database over newer unrelated edits unless intentionally recovering it. No
automatic rollback or VM restart occurs.
