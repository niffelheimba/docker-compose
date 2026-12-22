# Versioned Compose images and release notes

The December 21, 2026 registry audit replaces moving image defaults throughout
the repository, including archived stacks and optional profiles. Registry tags,
multi-platform manifest digests and published version labels were read without
pulling images or starting containers. The machine-readable observations are in
[image-pin-audit-2026-12-21.json](image-pin-audit-2026-12-21.json).

This work is published on a review branch. It has not been merged or deployed.
Active Arcane Git Syncs currently deploy Forgejo `main`; merging this branch
would therefore apply changes to their running projects. The older shared-checkout README's
claim that active syncs still used GitHub was superseded by current Forgejo
documentation and direct database inspection on December 21. Do not merge a channel switch as a cosmetic change.

## Channel changes to review before merging

| Image/project | Proposed reference | Deployment consideration |
| --- | --- | --- |
| Karakeep web | `0.36.0` plus verified release digest | Replaces a newer nightly with the older December 6 stable release. Take a consistent data backup and verify downgrade compatibility before deploying. Existing Meilisearch 1.57 and Chrome 124 pins are preserved; this audit does not establish that the older app supports the migrated search/data state. |
| Homelable backend/frontend/MCP | `4.0.0` plus each image's digest | Switches main-branch images to the matching published release. Back up application data and review the 4.0 migration/configuration notes. Optional MCP remains disabled unless its profile is enabled. |
| Orca slicing profile | `bambuddy-1.4.0` plus existing digest | Versioned alias has exactly the same digest as the previous pinned `latest`; this is an artifact-preserving tag change. No deployment needed by this review branch. |
| Fluxer first-party services | Individual timestamp versions plus digests | Each is verified equivalent to its current upstream `v1` alias at audit time. Services do not share one timestamp. This is a reproducible source snapshot, not a tested coordinated deployment or a claim that the old Compose template is compatible with these builds. |
| Archived and undeployed stacks | Verified published version and digest defaults | These are new reproducible defaults, not evidence of previous deployment. Archive exclusion from Renovate is preserved; do not start them against existing data without compatibility review. |

Fluxer and Authentik retain their environment override interfaces. Fluxer's
`FLUXER_IMAGE_TAG` must be unset to use the per-image pinned defaults; explicitly
setting it replaces those defaults and can intentionally opt into a moving
channel. Both example environment files now leave it commented out. No live
environment file was changed. Homelable's unused `HOMELABLE_VERSION` override is
removed from the example: all three image references are explicit in Compose so
Renovate can update them together.

## Maintenance

- Keep published image references as `version@sha256:manifest-digest`. Updating
  just the version while retaining an old digest does not change the artifact.
- A full publisher version need not have three components: SeaweedFS `4.47`,
  PostgreSQL `16.16-alpine`, and Zenika Chrome `124` are valid audited examples.
- Local `northlake/error-pages:1.0.0` builds remain versioned local builds and do
  not have a registry digest. Their source/build contexts remain unchanged.
- Run `node scripts/check-image-pins.cjs` to check all Compose defaults. This
  includes nested environment defaults, archives and profiles, and never reads
  deployment secrets. Environment overrides are outside the check's scope.
- Run `node --test renovate/nl10/release-notes.test.cjs` for companion validation.

The anonymous release-notes companion is included with the already-deployed
runner integration. It matches only the exact destination GitHub release tag,
allowing a `v` prefix difference and configured image-variant suffixes. It does
not infer a release from a moving alias, nor does it turn a digest rebuild into
a distinct version release. Some publishers have no GitHub Releases or use
build-specific tags (for example Fluxer timestamp builds); version pinning
cannot create release notes that the publisher did not publish. Those cases
remain explicit in comments. Source mappings can be extended in
`renovate/nl10/release-notes-sources.json`.

Existing Renovate update groups, database migration approval rules, archive
exclusions and automerge settings are preserved. This branch does not repair
Arcane's own WebUI self-updater or deploy the proposed image changes.

Upstream references: [Karakeep 0.36.0](https://github.com/karakeep-app/karakeep/releases/tag/v0.36.0),
[Homelable 4.0.0](https://github.com/Pouzor/homelable/releases/tag/v4.0.0),
[Renovate changelogs](https://docs.renovatebot.com/key-concepts/changelogs/).
