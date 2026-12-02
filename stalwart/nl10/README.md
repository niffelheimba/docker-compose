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

- Stalwart native administrator `admin@northlake.dev`:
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
`https://mail.home.northlake.dev`. Optional Stalwart OAuth registration and
interactive browser sign-in remain untested; authenticated JMAP is verified.

No public MX/SPF/DKIM/DMARC, WAN forwarding or existing provider cutover was
performed. External send/receive and mailbox-user provisioning remain separate.

## Recovery

Disable only this project's Git sync and stop project `stalwart` in Arcane.
Retain all three volumes. Remove only ProxyAuth's standalone `stalwart.yml`
router file if reverting routing. VM303 can be stopped without affecting other
VMs. Do not use `down --volumes` or delete the VM/disks to troubleshoot.

Official references: [Stalwart Docker](https://stalw.art/docs/install/platform/docker/),
[Bulwark Compose](https://www.bulwarkmail.org/docs/deployment/docker/compose).
