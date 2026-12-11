# Create, verify and restore backups

Use Python 3.14 or newer. Archive creation
requires a Core release providing `toolframe_core.maintenance.stopped_application`.
Restoring recorded environments also requires its public `application_lock` helper.
Web application recovery requires Core 0.8 or newer and Backup 0.2.1 or newer.
Sealed Web assets are retained with the application; recovery does not run an asset
compiler or fetch browser libraries. Install the operator extra from PyPI:

```sh
uv venv --python 3.14
uv pip install 'toolframe-backup[operator]>=0.2.2,<0.3'
# Stop the application's host and workers cleanly before creating the archive.
archive_dir="$(pwd -P)/backups"
.venv/bin/toolframe-backup create --home ./app --directory "$archive_dir"
.venv/bin/toolframe-backup list --directory "$archive_dir"
.venv/bin/toolframe-backup verify "$archive_dir/backup-ID.zip"
.venv/bin/toolframe-backup restore "$archive_dir/backup-ID.zip" --destination ./recovered-app
# Optional local-only reconstruction (requires every exact-hash dependency locally):
.venv/bin/toolframe-backup restore "$archive_dir/backup-ID.zip" --destination ./offline-recovered-app --offline --wheelhouse ./wheelhouse
```

Replace `ID` and `PLAN_ID` with the values returned by the preceding commands.

The standalone CLI takes its paths from the command line. `create --home`
selects the stopped source application. For `create` and `list`, pass the
catalog's effective absolute archive directory with `--directory`.
`restore --destination` selects the new application home. These arguments are
required even when the catalog has environment overrides. Standalone `list`
reports its own default `retention_keep` of 10. The running catalog reports
the configured count used for retention previews.

The CLI prints nonsecret JSON summaries; errors use exit code 2 and interruption
uses 130. New backup directories and restored directories have mode 0700. Archive
files and restored payload files have mode 0600; uv sets reconstructed environment
file modes. Existing backup directories must already have
mode 0700. Restore requires a new destination with an existing parent directory;
it never replaces an existing home, including an empty directory.
Supported restore paths include spaces and Unicode. Paths containing quotes,
backslashes or control characters are rejected before staging.
File URI wheel locators encode spaces, Unicode and URI delimiters such as `#`, `?`
and `%`; direct wheel paths retain their filesystem spelling.

To install the catalog with TOML settings, declare the plugin in
`app/toolframe.toml` and set `destination` to your absolute archive directory.
Core resolves the package from PyPI.

```toml
[plugins.backup]
source = "pypi:toolframe-backup>=0.2.2,<0.3"
enabled = true

[plugins.backup.config]
destination = "/srv/toolframe-backups"
retention_keep = 10
```

```sh
toolframe-core --home ./app plan
toolframe-core --home ./app apply --plan-id PLAN_ID
```

An installed Dashboard or MCP provider consumes the plugin's ordinary resources.
Grant `backup.read` to catalog readers. Verification and retention actions require
the built-in `system.plugins.manage` (Manage plugins) operator permission.
See the [catalog guide](../src/toolframe_backup/docs/usage.md) for environment
overrides, service methods, verification records and the retention workflow.

## Support limits

- Version 1 supports local in-home files and local SQLite stores accepted by Core's
  stopped maintenance inventory. Live or uncertain workers, pending recovery,
  and external SQL are rejected by Core. Back up asset directories outside the
  source home separately. S3 and other remote archive destinations are not implemented.
- Archives are **unencrypted** and contain private keys, configuration and database
  contents in their payloads. Store them in an operator-controlled local directory.
  The public manifest contains identity, hashes, store ownership, retained-key
  requirements and dependency prerequisites, without credential URLs or key bytes.
- SHA-256 checks detect corruption. They are not signatures and do not authenticate
  an archive against an attacker who can replace both payload and manifest.
- Offline means the source host is stopped and the CLI needs no running application.
  Restore reconstructs omitted backend/UI/Web environments with uv from protected original
  exact pylocks before reporting `ready: true`. It uses the final absolute directory
  under Core's public application lock so console-script shebangs remain valid. Missing
  dependency wheels require exact-hash wheels from a supplied wheelhouse or network;
  an air-gapped restart is not guaranteed. uv performs locked dependency acquisition;
  the CLI has no independent downloader. `--offline` forbids network acquisition and
  `--wheelhouse` supplies local candidate wheels. Recovery requires the original Python
  implementation, OS and machine architecture. A recorded two-component Python
  version requires the same major/minor; a recorded three-component version requires
  the exact patch too. The complete operator interpreter is checked against
  Requires-Python, environment markers and wheel tags before publication. Reconstruction
  requires compatible exact-hash wheels and supports at most 100 distinct environments;
  source builds are disabled. Subprocess output is suppressed to protect credentials.
  A failed reconstruction removes only the new destination created by that restore.
- A recovered clone retains the application ID and composition. Supply its
  deployment environment when restarting Core and point absolute asset paths at
  the restored files. Run only one copy with a given external identity at a time.
  External state is outside the supported recovery scope.
- Atomic restoration is supported on macOS and Linux. Default limits are 10,000
  files, 512 MiB per payload file, 2 GiB total payload, 4 MiB manifest, 3 GiB archive,
  16 MiB protected environment payload and a maximum decompression ratio of 200.
  ZIP central-directory size/count are checked before indexing. The catalog scans at
  most 1,000 archives.

See the [archive architecture](../docs/architecture.md) and
[offline recovery decision](../docs/adr/0001-stopped-recovery-and-directory-catalog.md).
