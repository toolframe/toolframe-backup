# Releasing toolframe-backup

The distribution name is `toolframe-backup`. The version is defined in `pyproject.toml`.
Release tags must exactly match `v<project.version>`. Ordinary CI never uploads
packages. The manual `publish.yml` workflow reruns validation and publishes only
the wheel and sdist whose filenames and SHA-256 hashes match that run's
validation output.

## Validate

Run from the repository with Python 3.14.7 and uv 0.12.8:

```sh
python3.14 scripts/validate_release.py --output build/release-dist --pypi-selections build/pypi
```

Both output directories must be new or empty. To test local pre-publication
wheels, use `--wheelhouse /path/to/matching-wheels` in place of `--pypi-selections`.
The check builds the wheel and sdist, verifies metadata and licenses, runs Ruff
and package tests, and installs each distribution in a fresh consumer environment.
Optional database/service integrations require their documented fixtures.

The CI artifact `toolframe-pypi-selections` contains separate `worker-latest` and
`operator-latest` selections. Each `selection.json` records the candidate digest
and the published dependency versions, wheel filenames, URLs and SHA-256 hashes.
The worker resolves its SDK independently. The operator resolves an SDK compatible
with Core's declared requirements. The macOS and compatibility jobs verify the
same selections before installation. Minimum checks resolve the declared lower
bound in their own environments.

CI builds and tests the distributions on Ubuntu. The macOS job installs the
same validated wheel and checks the Backup plugin and command-line entry points.
It tests archive permissions and catalog operations, restores executable uv
environments offline, and verifies that rollback holds the recovery lock.

Publish any newly required SDK version before the plugin. Compatible Core or SDK
updates alone do not require a plugin release. The operator extra also requires the released `toolframe-core` package. The coordinated order and native CLI channels are documented in
[Toolframe's release guide](https://github.com/toolframe/toolframe-core/blob/main/docs/releasing.md).

## Trusted Publishers

Create a GitHub environment named `pypi`. On PyPI, configure a normal or
pending Trusted Publisher with these values:

| Field | Value |
| --- | --- |
| Project | `toolframe-backup` |
| GitHub owner | `toolframe` |
| GitHub repository | `toolframe-backup` |
| Workflow filename | `publish.yml` |
| Environment | `pypi` |

If publishing from another owner, use that actual owner in the publisher binding.
Follow [PyPI's Trusted Publishing guide](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
Only the publishing job receives `id-token: write`; no PyPI API-token secret is
needed. Configure environment reviewers and release-tag protections as appropriate.

Jobs that fetch sibling repositories support the optional read-only
`TOOLFRAME_READ_TOKEN` GitHub secret. It must be able to read those repositories
while they are private. Public siblings require no extra token; secrets are not
available to untrusted fork PRs. `TOOLFRAME_REPOSITORY_OWNER` overrides the trusted
sibling owner where the workflow exposes that variable.

## Publish and verify

After the release commit and matching tag are available remotely, manually run
`publish.yml` at the matching `v<project.version>` tag to publish to PyPI.
The workflow checks the tag against the package version. It publishes the Ubuntu
wheel and sdist from the same run after package CI, both SDK compatibility checks
and both Core maintenance checks pass. Changes to a published file require a
new version.

After PyPI publication, verify a clean installation:

```sh
uv venv --python 3.14.7 build/consumer
uv pip install --python build/consumer/bin/python 'toolframe-backup==0.2.2'
uv pip check --python build/consumer/bin/python
```

Test the specific artifact with dependencies from PyPI. Local artifact checks
alone do not demonstrate that the published package resolves correctly from
PyPI. Keep logs, hashes and exact revisions in CI artifacts or ignored local
evidence directories.
