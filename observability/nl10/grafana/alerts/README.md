# Northlake alert policy — 2026-12-23

`rules.json` is the reviewed Grafana provisioning API snapshot (38 rules), not a
Grafana file-provisioning document. Grafana's database remains the live rule store;
Compose sync alone does not apply this snapshot. Update by UID through the
provisioning API, preserving provenance and unrelated live edits. Never bulk
restore the snapshot over newer changes. The four system rules belong to
`observability` / `System Resources`, evaluated every minute.

## System resources

| Signal | Condition | Severity |
| --- | --- | --- |
| CPU | 5-minute CPU busy ratio across logical CPUs >=90% for 15 minutes | warning |
| RAM | 1 - MemAvailable / MemTotal >=90% for 15 minutes | warning |
| Storage | Each local filesystem unavailable ratio, or each active local LVM-thin data pool used/capacity, >=90% for 15 minutes | warning |
| Kernel OOM kill | Increase in node_vmstat_oom_kill over 5 minutes; no pending delay | critical |

This is the complete resource-alert scope requested by the operator. No swap,
load-average, inode, generic memory-pressure or extra capacity thresholds added.
Every enrolled Linux host/guest/cloud endpoint is independently evaluated.
Identity uses stable host labels, so VM relocation does not reset pending time.
The dashboard supplies current placement; no physical-plus-guest sum is used.

Storage alerts deliberately use each device, rather than the dashboard's
capacity-weighted host aggregate. Bind mounts collapse to one device; virtual,
remote and Docker overlay filesystems are excluded. Directory pool aliases are
already covered by filesystem metrics. Thick LVM allocation is not filesystem
fullness. Shared NFS/TrueNAS capacity and thin-pool metadata fullness are outside
this local filesystem/thin-data scope; appliances remain inventory-only.
Storage unavailable includes reserved blocks, consistent with unprivileged df
availability. A thinpool: device uses PVE data allocation instead.

Alloy's vmstat collector reads only oom_kill. Kernel global and memory-cgroup
kills increment this kernel counter. Counter resets are handled by increase;
existing nonzero counters do not alert without a new increase. A kill before
the first sample cannot be reconstructed. Userspace killers (systemd-oomd) and
application allocation errors are not kernel OOM kills. Existing application
fatal/memory-exhaustion log alerts remain separate evidence and can correlate
with a kernel event. Never induce an OOM on a production system to test this.

Missing telemetry is unknown. Whole-query No Data keeps the prior state;
execution errors surface as Error. Missing series wait 15 evaluations before
Grafana eviction; this is a grace period, not proof of health. The dashboard's
collector coverage must be checked during telemetry failure. There is no new
resource telemetry-loss alert outside the requested scope. New rules retain
firing for 2 minutes to reduce flapping. A rolling OOM window clearing means no
recent observed kills, not confirmed application recovery.

## General severity and routing review

Severity is assigned in each Grafana rule's `labels.severity`. Valid labels are
`critical`, `warning`, `info`. The installed OpsiMate 0.1.11 adapter copies Grafana
labels to tags, and normalizeIncoming converts tags.severity to its first-class
severity. Its installed normalization preserves these three values unchanged;
unrecognized values default to warning. No alternate mapping is required.

- Critical: confirmed container/recording/replication failure, kernel OOM kill,
  and fatal/integrity log signals requiring immediate investigation. A fatal log
  signal is explicitly not proof that a service is down.
- Warning: sustained utilization, degraded/unknown checks, failed jobs,
  authentication rejection bursts, policy denials, and root login for review.
- Info: routine successful access changes and account/group audit events.

All 34 pre-existing rules were reviewed for queries, threshold/pending duration,
severity, No Data/error handling, annotations and routing. Retained dedicated
health, security, integration, job, camera and availability rules. Generic errors
already exclude services with dedicated rules; existing freshness checks and
state retention prevent log silence from being mistaken for positive recovery.
No unrelated application threshold was changed.

Changes to existing rules: root SSH login critical -> warning (successful root
authentication alone is not evidence of compromise); account/group change
warning -> info (also matches planned administration/package installation);
both integration rules execErrState Alerting -> Error (query failure is not a
measured integration failure). Remaining severities retained with their stated
operational meaning. No per-rule direct notification receiver bypasses routing.

Policy reviewed: first route sends all severities to OpsiMate and continues;
info then goes to the empty receiver; critical goes to Discord with 20-second
group wait / 4-hour repeat; other alerts go to Discord with 1-minute wait /
12-hour repeat. Discord and contact point credentials were not modified.
OpsiMate groups by folder/alertname; each instance keeps its fingerprint and
host/device labels. Do not infer incident deduplication across separate rules.

## Recovery and evidence

Pre-change complete API response is retained privately in this task's work
directory as alerts-before.json. Recover only affected UIDs using their previous
request bodies; delete only the four northlake-{cpu,ram,storage}-90 / oom-kill
UIDs if removing these new rules. Do not restore an entire Grafana SQLite
database over newer unrelated configuration. Alloy configs retain existing
installer backup paths documented in ../../README.md; revert source before
reconciling live config to avoid Arcane restoring an obsolete version.

Primary references:
- https://grafana.com/docs/alloy/latest/reference/components/prometheus/prometheus.exporter.unix/#vmstat
- https://github.com/torvalds/linux/blob/master/mm/oom_kill.c
- Installed OpsiMate server source maps at commit 0403a4c (read-only inspection).

## Executed validation

Applied the four new rules and four existing-rule changes through Grafana's API;
readback shows all38 rules healthy after actual evaluation, with no query errors.
The System Resources group evaluates every60seconds:10CPU,10RAM,18storage
(16filesystem devices and2thin pools),10OOM instances. Initial live readings put
PVE1 RAM and PVE2 root filesystem into Pending; the full15minute live period was
not bypassed. CPU and OOM normal. Main dashboard queries/recording-rule regression
tests and placement4tests still pass. Repeated Alloy reconciliation changed=false
on all10; existing Docker/journal ingestion verified on all3logging systems.

Isolated, networkless promtool fixtures verify inclusive90percent, pending just
before/at15minutes, zeroavailablefullfilesystem, binddedup, a largefreefilesystem
not masking a smallfullone, localthinpool threshold, newOOMincrease, historical
counter exclusion and counterreset. These exercise expressions and equivalent
pending semantics; live Grafana evaluation independently verifies its expression
pipeline. No production workload was stressed or killed.

Direct systemctl checks show systemd-oomd not installed/active on all10enrolled
systems. Direct kernel counters match metrics: Multi17historical, others0 at
inspection; no new observed kill. Existing OpsiMate Grafana warning has matching
first-class severity/tag and there are0severitytag mismatches. Routing readback
is unchanged. Natural firing of the new rules is subject to their15minute timer;
no synthetic Discord/OpsiMate test notification was sent in this extension.
