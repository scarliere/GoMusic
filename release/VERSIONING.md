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

## Signed application updates

Beta.2 has no pinned key. Keep installation disabled until platform verification and a manual release carrying the reviewed Ed25519 public PEM in `gomusic/update_worker.py`. Keep private signing material outside the repository and build. For Windows portable updates sign the checksum of the complete GoMusic-X.Y.Z-Windows-x64-Portable.zip using the same sidecar format below. Ship both sidecars alongside the ZIP. Test on a disposable portable room first. The application-only format is `GoMusic-X.Y.Z-app1.zip` (include any beta suffix in the version), with only the clean distributable `gomusic/` tree, no credentials or room data. Attach `.zip.sha256` containing the lowercase SHA-256 hex digest, two spaces, ZIP basename and LF, plus `.zip.sig` containing the raw Ed25519 signature over those exact checksum bytes. Do not offer this format for runtime, dependency or launcher changes. Publish the full versioned archive for manual upgrades.

Starting with 0.18.0 the Windows release account uses a DPAPI-protected key in %LOCALAPPDATA%\GoMusicRelease\portable-ed25519.dpapi. Install pywin32 in the release environment only. After reviewing the build, run python -m scripts.windows.sign_release from the repository root. Keep a secure independent recovery backup. A copy of the DPAPI file alone cannot restore a lost Windows profile.

For an external Ed25519 PEM key and OpenSSL 3, run from the release output directory in PowerShell with $zip set to the ZIP basename and $keyPath pointing outside the checkout. Verify the checksum against the ZIP and confirm the public key matches the pinned key before publishing.

```powershell
openssl pkeyutl -sign -rawin -inkey $keyPath -in "$zip.sha256" -out "$zip.sig"
openssl pkeyutl -verify -rawin -pubin -inkey $publicKeyPath -in "$zip.sha256" -sigfile "$zip.sig"
```
