"""Run the pinned SDK compatibility driver against this run's verified PyPI files."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urldefrag

from packaging.requirements import Requirement


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--mode", choices=["minimum", "latest"], required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        constraints = Path(temporary) / "verified.txt"
        subprocess.run(
            [
                sys.executable,
                Path(__file__).with_name("pypi_selection.py"),
                "verify",
                "--directory",
                args.selection,
                "--candidate-wheel",
                args.wheel,
                "--wheel-constraints",
                constraints,
            ],
            check=True,
        )
        command = [
            sys.executable,
            args.driver,
            "--project",
            ".",
            "--mode",
            args.mode,
            "--wheel",
            args.wheel,
            "--output",
            args.output,
        ]
        for line in constraints.read_text().splitlines():
            if line and not line.startswith("#"):
                requirement = Requirement(line)
                path = Path.from_uri(urldefrag(requirement.url).url)
                flag = (
                    "--sdk-wheel"
                    if requirement.name == "toolframe-sdk"
                    else "--dependency-wheel"
                )
                command.extend([flag, path])
        if "--sdk-wheel" not in command:
            raise ValueError("The selected worker dependencies must include the SDK")
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
