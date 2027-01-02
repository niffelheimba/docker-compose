# Northlake Kener — OCI1

Kener v4 serves **https://status.cloud.northlake.dev/** on `nl00-vm-multi-01`.
Its project and Redis are at
`/home/docker-secure/docker-compose/kener`. SQLite and Redis use named volumes.
Kener reaches the existing fixed-target GameDig and RDAP adapter on `gatus_probe`;
Redis is only on Kener's internal network. Traefik reaches Kener on `uptime-net`,
and the published host port is loopback-only. Gatus feeds the existing
Grafana → OpsiMate and Discord routes while Kener serves the status page.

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
the 21 imported checks. Revoke the API key after import and readback; Kener
keys have full privileges.

The import preserves monitor names, request timeouts, certificate exceptions,
redirect behavior, exact HTTP status conditions, the Minecraft health flag and
the three RDAP thresholds. Kener runs the old 45-second and 60-second checks
once per minute and the expiry checks daily at 00:00 UTC. Check results before
publishing; Kener's API requires a default status and the import uses `DOWN`.
The page API takes a flat ordered monitor list; the four original sets are
ordered together, with **Domain Registration** last. Existing Gatus history
stays in Gatus SQLite; it is not written into Kener.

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
notifications unset while Grafana takes availability results from Gatus.

To roll back the public page, point the `status` service back to
`http://gatus:8080`. The original live Traefik files are in
`/home/docker-secure/backups/kener-ingress-20270102T073719Z`; apply the
status-only changes if other routers have changed since that snapshot.
Gatus history and alerting continue through the rollback.
