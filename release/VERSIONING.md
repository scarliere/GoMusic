# GoMusic versioning policy

GoMusic uses `X.Y.Z` semantic versions.

- `X` — incompatible changes. Increment when an upgrade may break an existing installation, database, API client, deployment workflow, or expected user behavior. Every major release must include explicit migration and rollback instructions.
- `Y` — substantial backward-compatible features. Increment for new workflows, meaningful UI or API capabilities, new persistence structures with automatic migrations, or major internal improvements that preserve existing compatibility.
- `Z` — backward-compatible fixes to current features. Increment for bugs, security corrections, packaging repairs, and small refinements that do not introduce a substantial new capability.

Examples:

- `0.2.0` → `0.2.1`: fix a stalled slave progress bar.
- `0.2.1` → `0.3.0`: add playlists while preserving existing libraries and APIs.
- `0.3.0` → `1.0.0`: replace the database or API in a way requiring manual migration.

## Release discipline

Every release must:

1. Keep `pyproject.toml` and `gomusic.__version__` identical.
2. Add a dated `release/CHANGELOG.md` entry.
3. Add a narrative entry to `release/UPGRADE-JOURNAL.md` for any `X` or `Y` release.
4. State compatibility, data migration, service restart, verification, and rollback impact.
5. Name install and update archives with the exact version.
6. Publish a SHA-256 checksum.
7. Pass the complete automated test suite before packaging.

During the pre-1.0 period, `0.Y.0` releases can still evolve quickly, but compatibility follows the definitions above rather than Semantic Versioning’s looser interpretation of zero-major releases.
