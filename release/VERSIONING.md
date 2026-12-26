# GoMusic versioning policy

GoMusic follows [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) using `MAJOR.MINOR.PATCH`. The public compatibility contract covers documented HTTP and Socket.IO interfaces, CLI options, installation and upgrade workflows, and access to existing room data.

Choose the highest applicable change since the last stable release. Reset every lower component to zero. Examples below start from `0.19.0`.

| Change | Next version | Example |
| --- | --- | --- |
| Patch | `0.19.1` | Backward-compatible bug fix, security correction or packaging repair |
| Minor | `0.20.0` | Backward-compatible feature or public API deprecation |
| Major | `1.0.0` | Establish the stable public API, including any planned incompatible changes |

During initial development GoMusic keeps the same compatibility commitments for patch and minor releases. Review any breaking change before declaring 1.0.0. After 1.0.0, incompatible public API changes require a major bump. Document migration and rollback for every major release.

Use `0.20.0-beta.1`, `0.20.0-beta.2`, then `0.20.0` for successive previews and the final release. Prefix Git tags with `v` only. Never replace a published version or move its tag. Release corrections under a new version.

## Release discipline

Every release must:

1. Keep `pyproject.toml` and `gomusic.__version__` identical.
2. Add a dated `release/CHANGELOG.md` entry.
3. Add a narrative entry to `release/UPGRADE-JOURNAL.md` for any major or minor release.
4. State compatibility, data migration, service restart, verification, and rollback impact.
5. Name install and update archives with the exact version.
6. Publish a SHA-256 checksum.
7. Pass the complete automated test suite before packaging.
8. For every stable and prerelease build, assess Windows, macOS and Linux installation types. Publish a signed in-app update wherever the installed updater can safely apply the release. Always provide a versioned manual upgrade and instructions for every platform.
9. Test each offered update format in a disposable room before publication, including signature verification, upgrade, restart and rollback. After publication, verify discovery from a compatible previous version on the intended channel.
10. List supported in-app upgrades and manual steps in the release notes. For each manual-only installation type, explain the blocker and track any remaining work in the roadmap.

## Signed application updates

An installation without the trusted signing key needs a manual upgrade to a build containing the reviewed public key in `gomusic/update_worker.py` before it can install signed updates. Keep private signing material outside the repository and build. For Windows portable updates sign the checksum of the complete GoMusic-X.Y.Z-Windows-x64-Portable.zip using the same sidecar format below. Ship both sidecars alongside the ZIP. Test on a disposable portable room first. The application-only format is `GoMusic-X.Y.Z-app1.zip` (include any beta suffix in the version), with only the clean distributable `gomusic/` tree, no credentials or room data. Attach `.zip.sha256` containing the lowercase SHA-256 hex digest, two spaces, ZIP basename and LF, plus `.zip.sig` containing the raw Ed25519 signature over those exact checksum bytes. Do not offer this format for runtime, dependency or launcher changes. Publish the full versioned archive for manual upgrades.

Starting with 0.18.0 the Windows release account uses a DPAPI-protected key in %LOCALAPPDATA%\GoMusicRelease\portable-ed25519.dpapi. Install pywin32 in the release environment only. After reviewing the build, run python -m scripts.windows.sign_release from the repository root. Keep a secure independent recovery backup. A copy of the DPAPI file alone cannot restore a lost Windows profile.

For an external Ed25519 PEM key and OpenSSL 3, run from the release output directory in PowerShell with $zip set to the ZIP basename and $keyPath pointing outside the checkout. Verify the checksum against the ZIP and confirm the public key matches the pinned key before publishing.

```powershell
openssl pkeyutl -sign -rawin -inkey $keyPath -in "$zip.sha256" -out "$zip.sig"
openssl pkeyutl -verify -rawin -pubin -inkey $publicKeyPath -in "$zip.sha256" -sigfile "$zip.sig"
```
