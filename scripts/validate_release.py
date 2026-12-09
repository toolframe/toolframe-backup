"""Validate publishable artifacts and their installed behavior in fresh environments."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = "3.14.7"
CONSUMER_CHECK = """
import importlib, importlib.metadata as m, json, pathlib, subprocess, sys, urllib.parse
name, version, artifact = sys.argv[1:]
assert m.version(name) == version
distribution = m.distribution(name)
direct = json.loads(distribution.read_text('direct_url.json') or '{}')
url = urllib.parse.urlsplit(direct['url'])
assert url.scheme == 'file' and pathlib.Path(urllib.parse.unquote(url.path)).samefile(artifact)
assert not direct.get('dir_info', {}).get('editable', False)
module = importlib.import_module(name.replace('-', '_'))
location = pathlib.Path(module.__file__).resolve()
assert location.is_relative_to(pathlib.Path(sys.prefix).resolve())
plugin, = distribution.entry_points.select(group="toolframe.plugins")
assert plugin.load().id == plugin.name == "backup"
cli = pathlib.Path(sys.executable).with_name("toolframe-backup")
assert subprocess.check_output([cli, "--version"], text=True).strip() == version
print(json.dumps({'name': name, 'version': version, 'module': str(location),
                  'entry_points': len(distribution.entry_points)}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--output", type=Path, help="Build and validate both distributions"
    )
    mode.add_argument(
        "--check-wheel",
        type=Path,
        metavar="DIRECTORY",
        help="Verify the previously built wheel in a fresh consumer environment",
    )
    parser.add_argument(
        "--skip-lint", action="store_true", help="Ruff is covered by the calling CI"
    )
    parser.add_argument(
        "--pypi-selections",
        type=Path,
        help="Create published dependency selections with --output or reuse them with --check-wheel",
    )
    parser.add_argument("--wheelhouse", action="append", type=Path, default=[])
    parser.add_argument("--release-ref", default="")
    args = parser.parse_args()
    document = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = document["project"]
    if args.release_ref and args.release_ref != f"refs/tags/v{project['version']}":
        parser.error(f"Release requires refs/tags/v{project['version']}")
    links = [
        part
        for path in args.wheelhouse
        for part in ("--find-links", str(path.resolve()))
    ]
    env = {
        key: value
        for key, value in os.environ.items()
        if key
        not in {"VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT_ENVIRONMENT"}
    }
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    with tempfile.TemporaryDirectory(prefix=f"{project['name']}-release-") as temporary:
        work = Path(temporary)

        def run(*command, cwd=ROOT):
            command = list(map(str, command))
            print("+ " + " ".join(command), flush=True)
            subprocess.run(command, cwd=cwd, env=env, check=True)

        def environment(name):
            path = work / name
            run("uv", "venv", "--python", PYTHON, path)
            return path / "bin/python"

        def constraints(role, wheel):
            if args.pypi_selections is None:
                return []
            directory = args.pypi_selections.resolve() / (role + "-latest")
            runner = [
                "uv",
                "run",
                "--no-project",
                "--python",
                PYTHON,
                "--with",
                "packaging>=25",
                "python",
            ]
            if args.output:
                run(
                    *runner,
                    "scripts/select_dependencies.py",
                    "--role",
                    role,
                    "--endpoint",
                    "latest",
                    "--wheel",
                    wheel,
                    "--output",
                    directory,
                )
            bound = work / (role + "-constraints.txt")
            run(
                sys.executable,
                "scripts/pypi_selection.py",
                "verify",
                "--directory",
                directory,
                "--candidate-wheel",
                wheel,
                "--wheel-constraints",
                bound,
            )
            return ["--constraint", bound]

        def check_consumer(name, artifact, dependencies):
            python = environment(name)
            run(
                "uv",
                "pip",
                "install",
                "--python",
                python,
                "--no-sources",
                *links,
                *dependencies,
                artifact,
            )
            run("uv", "pip", "check", "--python", python)
            run(
                python,
                "-I",
                "-c",
                CONSUMER_CHECK,
                project["name"],
                project["version"],
                artifact,
                cwd=work,
            )
            return python

        if args.check_wheel:
            wheels = list(args.check_wheel.resolve().glob("*.whl"))
            if len(wheels) != 1:
                parser.error(
                    "--check-wheel requires a directory containing exactly one wheel"
                )
            worker = constraints("worker", wheels[0])
            python = check_consumer("wheel-consumer", wheels[0], worker)
            run(
                "uv",
                "pip",
                "install",
                "--python",
                python,
                "--no-sources",
                *links,
                *worker,
                "pytest>=8,<10",
                "pytest-asyncio>=1,<2",
            )
            run(
                python,
                "-I",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "tests/test_archive.py",
                "tests/test_archive_security.py",
                "tests/test_catalog.py",
                "tests/test_environments.py::test_real_uv_restore_console_script_uses_final_home",
                "tests/test_environments.py::test_failed_hydration_rolls_back_new_home_while_guard_held",
                "tests/test_environment_uri_paths.py::test_real_uv_offline_restore_encodes_uri_but_preserves_filesystem_path",
            )
            return

        output = args.output.resolve()
        if output.exists() and any(output.iterdir()):
            parser.error("--output must be absent or empty")
        dist = work / "dist"
        run("uv", "build", "--no-sources", "--python", PYTHON, "--out-dir", dist, ROOT)
        (wheel,) = dist.glob("*.whl")
        (sdist,) = dist.glob("*.tar.gz")
        worker = constraints("worker", wheel)
        operator = constraints("operator", wheel)
        with zipfile.ZipFile(wheel) as bundle:
            names = bundle.namelist()
            metadata = BytesParser().parsebytes(
                bundle.read(next(n for n in names if n.endswith(".dist-info/METADATA")))
            )
            assert metadata["Name"] == project["name"]
            assert metadata["Version"] == project["version"]
            assert metadata["License-Expression"] == project["license"]
            assert "byfb" in metadata["Author-email"]
            assert len(metadata.get_all("Project-URL", [])) >= 3
            for name in project["license-files"]:
                assert (
                    bundle.read(
                        next(n for n in names if n.endswith("/licenses/" + name))
                    )
                    == (ROOT / name).read_bytes()
                )
        with tarfile.open(sdist) as bundle:
            source_names = bundle.getnames()
        forbidden = {".git", ".local", ".issues", ".worktrees", ".venv", "__pycache__"}
        assert not any(
            forbidden.intersection(Path(name).parts) for name in names + source_names
        )
        run(
            "uv",
            "tool",
            "run",
            "--python",
            PYTHON,
            "--from",
            "twine==7.0.0",
            "twine",
            "check",
            "--strict",
            wheel,
            sdist,
        )

        extras = sorted(project.get("optional-dependencies", {}))
        requirement = str(wheel) + ("[" + ",".join(extras) + "]" if extras else "")
        groups = document.get("dependency-groups", {})
        development = [*groups.get("dev", []), *groups.get("integration", [])]
        assert all(isinstance(item, str) for item in development)
        python = environment("tests")
        run(
            "uv",
            "pip",
            "install",
            "--python",
            python,
            "--no-sources",
            *links,
            *operator,
            requirement,
            *development,
        )
        run("uv", "pip", "check", "--python", python)
        if not args.skip_lint:
            run(python, "-I", "-m", "ruff", "check", "src", "tests", "scripts")
        run(
            python,
            "-I",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
        )

        check_consumer("wheel-consumer", wheel, worker)
        check_consumer("sdist-consumer", sdist, worker)
        output.mkdir(parents=True, exist_ok=True)
        for artifact in (wheel, sdist):
            shutil.copy2(artifact, output / artifact.name)
        hashes = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (wheel, sdist)
        }
        if github_output := os.environ.get("GITHUB_OUTPUT"):
            with Path(github_output).open("a", encoding="utf-8") as stream:
                print(f"sha256={json.dumps(hashes)}", file=stream)
        print(
            json.dumps(
                {
                    "package": project["name"],
                    "version": project["version"],
                    "passed": True,
                    "sha256": hashes,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
