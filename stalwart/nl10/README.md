# Stalwart and Bulwark — NL10

PVE1 VM303 `nl10-vm-stalwart-01` runs Ubuntu 26.04 LTS,
2 vCPUs, 3 GiB RAM and a 64 GiB local-lvm disk on VLAN50.
Static address: `10.10.50.91/24`, gateway/DNS `10.10.50.1`,
MAC `BC:24:11:2A:16:18`. Proxmox cloud-init and guest netplan use this address;
a matching UniFi reservation prevents DHCP allocation to another client.

- Stalwart admin: https://stalwart.home.northlake.dev/admin/
- Bulwark webmail: https://mail.home.northlake.dev/
- Mail-address domain: `northlake.dev`.
- Both HTTPS routes use the existing private-network allowlist and proxy TLS.
- Stalwart configuration/data and Bulwark state use separate persistent volumes.

## Arcane deployment

Environment `NL10-VM-STALWART-01` (`045bf683-e6ae-4702-bf47-cd99e7100c2d`)
has a dedicated 3.1.1 agent on standard Docker. Agent configuration lives at
`/opt/arcane/compose.yaml`, with projects mounted at `/opt/arcane/projects`.
The agent uses UID1000 and the Docker socket's existing GID986.
Its enrollment credential is root-private in `/etc/arcane/agent.env`.

Project `stalwart` (`50c5adda-f350-496c-ab58-d28c313e336b`) is managed by
Git sync `e4666df0-4787-45fb-badf-d969092787cf`: existing Forgejo source,
branch `main`, `stalwart/nl10/compose.yaml`, whole-directory sync,
automatic every five minutes, image pulling and deployment enabled.
Changed synchronized files can automatically redeploy this project.

The live project `.env` selects the private VM address for both HTTP backends.
It stays local and is preserved by Git sync. Compose defaults remain loopback
for safe first-run use on a fresh host. Set private binds only after bootstrap.

## Credentials and first run

Credentials remain outside Git and outside the synchronized project:

- Initial Stalwart bootstrap administrator (internal-directory password):
  root0600 `/etc/stalwart-deployment/initial-admin.json` on VM303.
- Bulwark native admin password:
  UID1000/GID9860600 `/opt/arcane/projects/.secrets/bulwark.env`, inside a0700
  directory. Compose requires this file; `ADMIN_PASSWORD` seeds Bulwark's native
  persistent password hash on first startup.

Replace initial credentials after taking ownership. Keep secrets out of Git.

For a fresh installation, create the private Bulwark env file and bootstrap
Stalwart through SSH forwarding while the web listeners remain loopback-only:

```sh
ssh -L 8080:127.0.0.1:8080 -L 3000:127.0.0.1:3000 service@10.10.50.91
```

Use `stalwart.home.northlake.dev`, domain `northlake.dev`, internal directory,
RocksDB and manual DNS. Restart Stalwart once after bootstrap.
The deployed server generated DKIM keys. Automatic ACME is disabled on Stalwart;
browser TLS terminates on the existing private proxy. Direct mail-protocol TLS
certificates require further configuration before client use.

Bulwark uses Stalwart's public HTTPS URL and internal `http://stalwart:8080`.
The standalone proxy definition in `docs/traefik/nl10/stalwart.yml` is installed
on ProxyAuth's watched dynamic directory. It permits CORS only for
`https://mail.home.northlake.dev`. Authenticated JMAP is verified.

## Kanidm sign-in

Both interfaces use the public Kanidm client `stalwart`, with PKCE and strict
callbacks. Stalwart Community accepts one external issuer, so Bulwark shares
`https://idm.northlake.dev/oauth2/openid/stalwart`. No OAuth secret is needed.
Stalwart also has a native WebUI OAuth client with the same ID for internal
authorization flows; this does not bypass the external directory.

Each app's users group contains `northlake_users` and its app-admin group.
Each app-admin group contains `northlake_admins`; `stalwart_admins` additionally
contains `bulwark_admins`, as approved. This grants family and guest users access
through the existing `northlake_users` hierarchy. The app groups control access
in Kanidm. They are not imported as Stalwart group accounts: Stalwart groups
are shared mailboxes, and their roles do not pass to their members.

Stalwart directory `jrobyxhiaaaa` validates the issuer and `stalwart` audience,
uses `preferred_username` with domain `northlake.dev`, with `claimGroups` unset.
Nicholas and Jacob were verified as current Kanidm mail-admin group members and
assigned Admin on their individual Stalwart user accounts. Ordinary new users
receive User. Bulwark's automatic admin access follows the individual Stalwart
administrator status. Changing Kanidm admin membership does not currently
synchronize the Stalwart role; an administrator must reconcile it explicitly.

Four initially imported group accounts were disconnected from users and given
empty roles/permissions. Their small initialized data is retained for recovery;
they should disappear from users' account switchers after a new sign-in.

After changing Application OAuth settings, use Stalwart's UpdateApps action to
regenerate served WebUI HTML. ReloadSettings alone did not publish OAuth client
metadata on version 1.2.2. Refresh the browser afterward.

The live Stalwart directory, groups, WebUI client and authentication settings
are persistent management configuration, not Compose-managed bootstrap settings.
Pre-change management and Bulwark data backups are root-private on VM303 under
`/etc/stalwart-deployment/oidc-20261202`. Interactive sign-in needs verification
with a normal Kanidm user; app accounts are provisioned when first authenticated.
The bootstrap password stops authenticating through the external directory once
credential caches expire. SSH recovery uses Stalwart's documented temporary
`STALWART_RECOVERY_ADMIN` procedure; no persistent recovery override is configured.
Do not enable recovery/migration mode for an ordinary login repair.

No public MX/SPF/DKIM/DMARC, WAN forwarding or existing provider cutover was
performed. External send/receive and mailbox-user provisioning remain separate.

## Recovery

Disable only this project's Git sync and stop project `stalwart` in Arcane.
Retain all three volumes. Remove only ProxyAuth's standalone `stalwart.yml`
router file if reverting routing. VM303 can be stopped without affecting other
VMs. Do not use `down --volumes` or delete the VM/disks to troubleshoot.

Official references: [Stalwart Docker](https://stalw.art/docs/install/platform/docker/),
[Bulwark Compose](https://www.bulwarkmail.org/docs/deployment/docker/compose).

## TrueNAS S3 blob storage

Verified on 2026-12-23 with Stalwart1.3.2. The Blob Store is S3-compatible;
RocksDB remains the local data store for accounts, configuration, message
metadata and the search index. Bulwark keeps its existing application volume.

- Endpoint: `https://s3.home.northlake.dev`, custom region `us-east-1`.
- Bucket: `stalwart`, backed by `NAS1/ObjectStorage/stalwart` on TrueNAS27.
- Private BUCKET layout, S3 permissions, bucket-owner-enforced ownership,
  no public grants. Dedicated non-login owner `svc_s3_stalwart`; its key cannot
  manage buckets. Cross-bucket reads and anonymous access were verified denied.
- Certificate verification stays enabled. Verify-after-write enabled,
  three retries and30second timeout. No key prefix or session token.
- Keys are file references in the existing `stalwart-etc` volume:
  `/etc/stalwart/s3-secrets/access-key` and `secret-key`, mode0400 owned by
  application UID2000, inside a0700directory. Keep these files with the etc
  volume during redeployment; no Compose secret values or new mount required.
- The BlobStore setting lives in Stalwart's persistent management database.
  Git sync therefore preserves it when recreating containers.

Existing blobs were migrated with the installed binary's native export/import.
Three original blob records were unchanged at cutover and copied to S3. A native
re-export using a scratch database with its local blob keyspace removed matched
the original blob export byte-for-byte. Both Stalwart and Bulwark subsequently
reported healthy, and both HTTPS interfaces returned200. No external message
was sent as part of validation.

Protected migration/recovery files are on VM303 under
`/etc/stalwart-deployment/s3-20261223`; native bucket provisioning recovery is
on TrueNAS under `/mnt/NAS1/.codex-backups/stalwart-s3-20261223`.
Original local blobs remain for rollback; production blob keys were not deleted.
Only an isolated scratch copy's blob range was cleared to satisfy the native
import empty-target check when moving from Default storage.

Back up the metadata database, etc volume/secrets and S3 bucket as a consistent
set. After accepting new mail into S3, simply selecting the old Default backend
will not recover those new blobs. Preserve/export new S3 data before any rollback.
This change did not add a backup schedule or move the metadata database off-VM.
