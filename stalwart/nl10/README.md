# Stalwart and Bulwark — NL10

Dedicated PVE1 VM303 `nl10-vm-stalwart-01`, Ubuntu 26.04 LTS,
2 vCPUs, 3 GiB RAM, 64 GiB disk, VLAN50. Initial DHCP address: `10.10.50.91`.
Reserve or statically assign the address before relying on permanent routing.

Stalwart serves `northlake.dev` mail under `stalwart.home.northlake.dev`.
Bulwark's intended HTTPS address is `mail.home.northlake.dev`.
Both images are pinned by release and digest. Stalwart configuration/data and
Bulwark configuration/sessions are separate persistent named volumes.

## Arcane deployment

The rootful Docker host runs its own Arcane agent. Select
`NL10-VM-STALWART-01`, existing Forgejo repository, branch `main`, Compose path
`stalwart/nl10/compose.yaml`, project `stalwart`, whole-directory sync.
Automatic sync every five minutes can redeploy this project when source changes.
Keep all credentials outside Git and outside the synchronized project directory.

## First run and routing

Setup ports are loopback-only initially. Use SSH forwarding:

```sh
ssh -L 8080:127.0.0.1:8080 -L 3000:127.0.0.1:3000 service@10.10.50.91
```

Complete Stalwart's bootstrap at `http://127.0.0.1:8080/admin` and Bulwark's
setup at `http://127.0.0.1:3000`. Initial bootstrap credentials/setup tokens
are emitted by the respective container logs; treat them as secrets.
Use hostname `stalwart.home.northlake.dev`, email domain `northlake.dev`,
and Bulwark JMAP URL `https://stalwart.home.northlake.dev`.
Configure Stalwart OAuth registration and CORS for
`https://mail.home.northlake.dev` before normal browser use.

After securing both apps, expose their HTTP listeners only to the private
reverse proxy and install HTTPS routes for the intended hostnames. Stalwart
HTTPS is published privately on8443. No public MX/SPF/DKIM/DMARC, WAN forwarding
or existing mail-provider cutover is performed by this Compose file.

## Recovery

Disable only this project's Git sync, then stop the `stalwart` project in Arcane.
Retain all three volumes. VM-level recovery can stop VM303 without affecting
other VMs. Do not use `down --volumes` or delete the VM/disks to troubleshoot.

Official references: [Stalwart Docker](https://stalw.art/docs/install/platform/docker/),
[Bulwark Compose](https://www.bulwarkmail.org/docs/deployment/docker/compose).
