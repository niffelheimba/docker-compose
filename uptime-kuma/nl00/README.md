# Retained Kuma rollback definition

OCI1 monitoring migrated to [Gatus](../../gatus/nl00/README.md).
The original container, image and data are retained, stopped, with automatic
restart disabled on the live container. This Git definition requires the
explicit `rollback` profile. Do not run it alongside production Gatus alerts.
See the Gatus README for private backup locations and manual rollback steps.
