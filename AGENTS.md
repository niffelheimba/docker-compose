# Northlake Docker Compose documentation

Follow the parent workspace instructions and the shared homelab journal rules.

When adding, moving, retiring or changing a service's deployment status, update
the root README's Mermaid service placement diagram and Layout catalog in the
same change. Group services under nl00 (cloud) or nl10 (home), include supporting
containers, and retain known host placement where documented. Fluxer belongs to
nl10 despite its unsuffixed path. Mark planned, undeployed and unverified stacks;
do not treat a Compose file's existence as proof of deployment.

Use the README and per-stack deployment documentation as Northlake architecture
context. Confirm fresh source/live evidence when a placement matters. Preserve
unrelated working-tree changes. Diagram maintenance does not authorize deploying
services or changing infrastructure.

## Commit and push

Commit and push completed task changes to the existing target remote by default,
unless the user explicitly says to wait or keep them local. Include README and
instruction changes; stage only this task's work and preserve unrelated edits.
Use an isolated worktree when needed and never force-push to overwrite others.
