# Alert annotation clarity — 2026-12-29

These patches update only Grafana annotations for the 34 rules whose messages
use query labels or measurements. They preserve queries, conditions, thresholds,
identity labels, no-data/error handling, evaluation timing and notification routes.
They do not change OpsiMate records, dashboards, enrichment or incidents.

Six per-host health/Docker-ingestion rules return scalar results. Their configured
host/resource labels are not available through the annotation `$labels` map, which
contains query labels only. Their messages and links now use the known constants.
Other rules use explicit `... unavailable` text when an instance label is absent;
links fall back to `All`. Missing measurements say `unavailable`, while a measured
zero still renders as zero. No missing data is interpreted as a healthy reading.

`annotation-patches.json` records the reviewed before/after annotations and fixed
labels by rule UID. It was generated from the current live provisioning export,
not by replacing live rules with the older repository snapshots. The full rollback
export remains private to the operator and is not committed here.

Validation uses Go's standard template engine with `missingkey=zero`, typed metric
maps, absent labels, an absent reference when another reference exists, and actual
zero/nonzero measurements. Populated annotations must remain identical:

```sh
go run validate.go annotation-patches.json
```

For later application, supply an existing authorized Grafana URL/token through
the environment. Never put credentials in this directory. Preflight is read-only:

```sh
python3 apply.py
python3 apply.py --apply --backup /private/path/rules-before.json
```

Application reads the current rule, checks expected annotations and fixed labels,
merges only annotations, checks for concurrent edits, then verifies every other
configuration field is unchanged. Already-applied patches are skipped. To restore
annotations while preserving all other current configuration:

```sh
python3 apply.py --rollback /private/path/rules-before.json
python3 apply.py --rollback /private/path/rules-before.json --apply --backup /private/path/rules-before-rollback.json
```

Changing annotation templates does not rewrite old OpsiMate rows. Records that
have no active Grafana fingerprint require a separate, history-preserving source
reconciliation; that work is intentionally outside this change.

Reference: https://grafana.com/docs/grafana/latest/alerting/alerting-rules/templates/reference/
