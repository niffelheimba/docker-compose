# Arcane lifecycle

Use Arcane's WebUI for manager and agent upgrades. Their live host-local Compose
files use an exact version tag **without** an `@sha256` pin. This is an intentional
exception to application image pinning: the self-updater checks a digest-pinned
reference before the newer version and can keep selecting the installed image.
Renovate excludes the Arcane image family so it cannot reintroduce that conflict.
Ordinary applications retain version/digest pins and Renovate's update policy.

The manager runs `getarcaneapp/manager`; agents run `getarcaneapp/agent`. The older
`nl00/docker-compose.yaml` using `getarcaneapp/arcane` is a legacy definition,
not the active manager deployment source. Do not deploy it over the current
manager without reconciling configuration and persistent storage first.
Arcane's own Git Sync cannot redeploy its running manager; keep its lifecycle
separate from application Git syncs.

## Recovery and verification

The 2026-12-22 WebUI compatibility repair recreated each instance using the same
image ID, preserving installed versions, data mounts and enrollment. Private
stopped-state data/config backups are under
`/var/backups/arcane-webui-unpin-20261223T*Z` on each host. Only Arcane containers
were recreated. This reference repair did not itself execute a release upgrade.
After a WebUI upgrade, verify its requested and installed versions, agent tunnel
reconnections and application container state. Database migrations require a
matched pre-upgrade data/config backup for rollback.

AMP uses the public cloud manager endpoint. The narrow cloud proxy rule in
`../traefik/nl00/config/arcane-home.yml` allows the verified home WAN `/32` for
Arcane only; update it if that address changes. Other private services keep their
existing access rules. Fluxer's actual VM address is `10.10.50.148` (PVE1 VM302);
the older saved SSH alias at `10.10.60.148` is stale.
