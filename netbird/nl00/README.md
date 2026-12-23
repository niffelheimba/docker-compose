# NetBird — OCI2

The existing `netbird` stack runs on `nl00-vm-multi-02` (OCI2).
Arcane Git sync should deploy `netbird/nl00/compose.yaml` from `main`, every
five minutes, with the project name `netbird`.

The initial pins match the running artifacts: server 0.85.1, dashboard
v2.101.0 and Traefik v3.6.25. Routine updates follow the repository's Renovate
policy; major updates require approval and manual merge.

This is an adoption of an existing installation. Before the first sync, back up
the existing project directory and both volumes. Do not create replacement
volumes or a second stack. The Compose definition explicitly reuses:

- `docker-secure_netbird_management` — database and server state.
- `netbird_netbird_traefik_letsencrypt` — existing ACME certificates.
- `netbird_netbird` — existing bridge, with Traefik at `172.30.0.10`.

Private server configuration remains at
`/home/docker-secure/netbird/config.yaml` on the Docker host, mounted into the
server at `/etc/netbird/config.yaml`. It must exist before deployment and must
never be added to Git. The dashboard uses a public OAuth client with an empty
client secret; its nonsecret settings are declared in Compose.

The rootless Docker socket remains `/run/user/1002/docker.sock`. The existing
container names and published ports 80/TCP, 443/TCP and 3478/UDP are preserved.
Do not remove the external network or volumes during rollback. Restore the
backed-up configuration with its matching application data if recovery is
required; a version rollback alone does not reverse database migrations.
