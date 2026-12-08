# Development and verification

Place the immutable matching Toolframe wheel set, including SDK, Core and their
prerequisites, in `build/wheelhouse/` before syncing. The Core wheel must provide the public
maintenance helpers used above. This library omits a committed `uv.lock` and
sibling source pins; development resolves dependencies from supplied or published
wheels.

```sh
uv sync --no-sources --find-links ./build/wheelhouse --extra operator --extra ui --group dev
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv build
```

Package tests cover archive boundaries with mocked Core inventories and guards, and
include real offline uv reconstruction of local environments in temporary homes.
Verify stopped-state eligibility, the actual Core lock and restored application,
Dashboard and client flows separately through an installed application. Package tests
do not establish remote-store or air-gap support.

Package CI passes its Ubuntu-built wheel to the minimum and latest supported SDK
checks. Changes to the maintenance code, its tests or package and CI configuration
also test the wheel with Core 0.7.0 and the newest supported Core. The CLI must
refuse backup for a running application and successfully back up, verify,
restore and restart a stopped application.

The weekly check builds one wheel and exercises the latest supported SDK and
Core. Manual compatibility runs and publication test both ends of each range.
