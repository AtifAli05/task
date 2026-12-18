# Local infrastructure

The root compose.yaml defines the isolated database and queue, one-shot migration, API, dispatcher, worker and Next server. Only the web port binds to loopback. The backend image uses an explicit file allowlist. The web image receives only its internal API address.

Use the development guide for startup and indexing. Use separate least-privileged database identities for migrations and runtime before any shared deployment. The local database bootstrap account has administrative rights.
