"""Select compatible published dependencies for a plugin worker or Core operator."""

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=["worker", "operator"], required=True)
    parser.add_argument("--endpoint", choices=["minimum", "latest"], required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    extras = project["project"].get("optional-dependencies", {})
    groups = project.get("dependency-groups", {})
    # The candidate wheel supplies its ordinary runtime requirements.
    requirements = []
    for name, values in extras.items():
        if args.role == "operator" or name not in {"operator", "tracing"}:
            requirements.extend(values)
    for value in groups.get("dev", []):
        if (
            args.role == "operator"
            or canonicalize_name(Requirement(value).name) != "toolframe-core"
        ):
            requirements.append(value)
    if args.role == "operator":
        requirements.extend(groups.get("integration", []))
    if args.endpoint == "minimum":
        package = "toolframe-sdk" if args.role == "worker" else "toolframe-core"
        source = (
            project["project"]["dependencies"]
            if args.role == "worker"
            else extras["operator"]
        )
        declared = [Requirement(value) for value in source]
        (requirement,) = [
            item for item in declared if canonicalize_name(item.name) == package
        ]
        (floor,) = [s.version for s in requirement.specifier if s.operator == ">="]
        requirements.append(f"{package}=={floor}")

    command = [
        sys.executable,
        str(ROOT / "scripts/pypi_selection.py"),
        "resolve",
        "--output",
        args.output,
        "--candidate-wheel",
        args.wheel,
    ]
    for value in requirements:
        command.extend(["--requirement", value])
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
