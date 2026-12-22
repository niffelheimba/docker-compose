# Renovate on Ubuntu Internal (nl10 Multi)

The pinned official Renovate CLI runs hourly against the Forgejo pilot repository
`nicholas/docker-compose`. It uses the dedicated restricted, nonadmin `renovate`
account, with write collaboration on this repository only. Its credential has
repository/issue write and user/organization read scopes; it is not a GitHub token.

There is no Docker socket, exposed port, automatic merge or deployment access.
Root `renovate.json` limits processing to Compose, maintains digest pins, creates
patch/minor and digest update PRs automatically, and requires Dependency Dashboard
approval before major update PRs. PR and branch creation have no hourly or
concurrency caps. Container updates are grouped by Compose file so an application
and its database can be reviewed together. Major upgrades have a separate group
and approval checkbox for each file. Kanidm server replicas remain one shared
group across sites (including both Docker Hub image spellings). Automerge is
disabled.
Archived/stopped/unverified variants remain excluded. Approvals happen on
Forgejo's Dependency Dashboard issue. Merging an update here does not deploy it.

## Deployment boundary

Arcane's existing Git syncs still point to GitHub and have not been migrated.
The deployed Renovate project uses a local `.env` override for the Forgejo
platform, API endpoint, repository and token-file location. This is separate
from changing an Arcane Git sync's repository/source configuration. The Forgejo
copy records the intended settings for a later deliberate source migration.
No existing local Git checkout remotes have been repointed.

After that later migration, source path is `renovate/nl10/compose.yaml`, project
`renovate`, with whole-directory sync for `config.js` and `run.sh`. Never include
host credentials in the Git sync. `RENOVATE_ENDPOINT` must end in `/api/v1/`.

## Credential and verification

The token is mounted read-only from `/etc/renovate/forgejo-token`. Keep its parent
directory root-owned mode 0700; the root-owned token file may be mode 0444 inside
that protected directory so the non-root container can read its secret mount.
Keep generated bot recovery credentials in a separate root-only file. Never put
tokens in Compose, repository configuration, chat, or a committed `.env`.

Write token rotations into the existing file or recreate only this service after
replacing the inode. An empty token causes an explicit waiting log, not an update
check. Validate changes with an authenticated `RENOVATE_DRY_RUN=full` run before
restarting the hourly worker for normal operation. Do not overlap manual runs
with a scheduled check. Logs and exit status distinguish successful checks from
the container merely being alive. GitHub API rate limits may affect optional
upstream release/changelog lookup without a separate GitHub read credential.

Stop this project to disable updates. Temporary clone/cache data is ephemeral;
there is no application data volume to restore. The one-time copies of GitHub
repositories are standalone Forgejo repositories, with no upstream sync/mirror.

References: https://docs.renovatebot.com/modules/platform/forgejo/ and
https://docs.renovatebot.com/getting-started/running/.


## Anonymous public GitHub release notes

`release-notes.cjs` runs after a successful Renovate check and maintains one
marked comment on each open PR authored by the authenticated bot, on a
`renovate/` branch with Renovate's metadata marker. It uses the existing Forgejo
secret for Forgejo only. GitHub REST requests are anonymous; no GitHub account,
PAT, or placeholder token is configured. Redirects are rejected.

The companion reads exact changed `image:` references from the PR diff. The
reviewed `release-notes-sources.json` maps image names to upstream repositories.
Add mappings there for additional images; do not assume the image name always
matches the source repository. It matches the destination release tag exactly
(with optional `v` prefix), not every intervening release. An optional mapping
object `{ "repo": "owner/repository", "stripSuffix": "-rootless" }` supports a
known image variant suffix. The newest 100 published releases are considered.
Digest-only changes and moving tags do not identify a distinct version release;
comments explain this and link upstream instead of copying unrelated latest notes.
Unknown mappings or missing exact releases are reported in the comment.

Comments have a stable marker and update only if their content changes. The
companion does not edit Renovate PR descriptions, merge PRs, or deploy updates.
It neutralizes upstream @mentions to avoid notifying Forgejo users. Bodies are
bounded; the upstream link retains the full release notes. GitHub errors leave
existing comments intact and defer affected PRs. Check the companion log separately
from Renovate's exit status; a companion failure does not stop future bot checks.

Missing versions are checked against exact release-tag endpoints (including the
`v` prefix variant), even when the list cache is fresh. Exact matches are cached
for one hour; confirmed 404s are retried after five minutes. Request failures
defer the PR without overwriting existing notes.

Release lists are cached for 24 hours under `/tmp/renovate-release-notes`, with
ETag revalidation, a default maximum 15 GitHub requests per run, one-second
spacing, and persisted 403/429 backoff. Cache survives hourly runs but is reset
when the container is recreated. Other clients sharing the host's public IP
share GitHub's anonymous allowance. Do not run the companion concurrently with
itself. Stop the worker before manual maintenance if its companion may be active.

Validation: `node --test release-notes.test.cjs`. Preview current open PRs inside
the deployed container with `node /opt/renovate/release-notes.cjs --dry-run`.
`RENOVATE_DRY_RUN` also suppresses all companion writes. A dry run may update the
local public-metadata cache. To disable only the companion set
`RELEASE_NOTES_ENABLED=false` and recreate the Renovate service. Other optional
settings: `RELEASE_NOTES_GITHUB_REQUEST_BUDGET` (1–30),
`RELEASE_NOTES_CACHE_DIR`, `RELEASE_NOTES_SOURCES`, and
`RELEASE_NOTES_FORGEJO_TOKEN_FILE`. Defaults work with this Compose project.
Manual overrides can be passed with `docker exec -e` or added to Compose.

The older statement about optional GitHub lookup is qualified: native Renovate
45.47.6 refuses GitHub changelog retrieval without a token; this companion uses
the separate public REST release endpoint instead. It needs no change to
Renovate's native authentication or changelog code.

Native changelog fetching is disabled with `fetchChangeLogs: off` and its missing
GitHub token warning is disabled with `githubTokenWarn: false`. The companion
continues to fetch anonymous notes and reports its own failures in runner logs.
