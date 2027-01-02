# Northlake Kener — OCI1

Kener v4 serves **https://status.cloud.northlake.dev/** on `nl00-vm-multi-01`.
Its project and Redis are at
`/home/docker-secure/docker-compose/kener`. SQLite and Redis use named volumes.
Kener reaches the existing fixed-target GameDig and RDAP adapter on `gatus_probe`;
Redis is only on Kener's internal network. Traefik reaches Kener on `uptime-net`,
and the published host port is loopback-only. Alloy scrapes Kener results
privately for the existing Grafana → OpsiMate and Discord routes.

## Owner setup and checks

Create `KENER_SECRET_KEY` in a mode-0600 host-local `.env` before `docker compose
up -d`. The first signup claims ownership. Forward local port 13000 to OCI1's
loopback port 13000 over SSH and open `http://localhost:13000/account/signin`.
Choose a local recovery account email different from the Kanidm account email;
Kener refuses to merge local and OIDC accounts. Keep local recovery available
until SSO is verified.

With Python 3 and PyYAML, check the import from the repository root:

```sh
python3 kener/nl00/import-gatus.py gatus/nl00/config/config.yaml --dry-run
```

Create a temporary Kener API key under **Manage → API Keys** and provide it in
`KENER_API_KEY` for the import, without `--dry-run`. Run through the SSH tunnel
or on OCI1 with the live Gatus configuration as the input file. The importer
targets a dedicated Kener instance and sets the home page's monitor list to
the `nl00 · Cloud` and `nl10 · Home` groups, the standalone Minecraft check,
and the `Domain Registration` group. The groups expand inline and preserve the
21 individual probes. Use `--stage-groups` to create the group monitors without
changing the home page; let them record a result before running the full import
on a live instance. Revoke the API key after readback; Kener keys have full privileges.

The import preserves monitor names, request timeouts, certificate exceptions,
redirect behavior, exact HTTP status conditions, the Minecraft health flag and
the three RDAP thresholds. Kener runs the old 45-second and 60-second checks
once per minute and the expiry checks daily at 00:00 UTC. Check results before
publishing; Kener's API requires a default status and the import uses `DOWN`.
Existing Gatus history stays in Gatus SQLite; it is not written into Kener.

## Kanidm and cutover

The confidential client is `kener` with issuer
`https://idm.northlake.dev/oauth2/openid/kener`, exact callback
`https://status.cloud.northlake.dev/account/oidc/callback` and scopes
`openid profile email`. Kanidm grants access only to `northlake_admins`. Kener
maps claim `kener_roles`, value `northlake_admins`, to `admin`. Local recovery
login remains available. Set `KENER_ORIGIN=https://status.cloud.northlake.dev`
in the deployment's private `.env`; the client secret stays outside Git.

The public Traefik route keeps `/status/all` and `gatus.cloud` redirects.
It blocks `/metrics`, `/api/v4` and `/healthcheck` at ingress. Keep Kener
notifications unset to avoid duplicating Grafana notifications.

## Grafana and rollback

The exporter reads Kener's SQLite database read-only and emits the original
metric name and labels. It uses only recorded probe results, not default,
incident or maintenance overlays. If any expected probe has no result within
five minutes (27 hours for the daily RDAP checks), the scrape fails so the
existing collector alert can detect it. The exporter inventory comes from
the retired Gatus configuration; set `KENER_ALERT_INVENTORY` when deploying
from a checkout where the configuration is at `gatus/nl00/config/config.yaml`.
When changing Kener checks, update the inventory and coverage deliberately.

To roll back, start the Gatus collector with its `rollback` profile and verify
its private metrics. Restore the status target `http://gatus:8080` and the
Alloy target `gatus:8080`, then reload Alloy. The original files are in
`/home/docker-secure/backups/kener-ingress-20270102T073719Z` and
`/home/docker-secure/backups/kener-alloy-20270102T074209Z`; apply the
status-only changes if other configuration has changed since those snapshots.
The stopped collector and its SQLite history are kept for this recovery.
