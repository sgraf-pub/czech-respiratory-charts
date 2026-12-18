#!/usr/bin/env python3
"""Executable entry script for the SZU respiratory virus spread chart generator."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path


def _ensure_runtime_dependencies() -> None:
    """Re-exec with repo .venv Python if dependencies are missing in current interpreter."""
    missing = [
        pkg
        for pkg in ("defusedxml", "matplotlib", "requests")
        if importlib.util.find_spec(pkg) is None
    ]
    if not missing:
        return

    repo_root = Path(__file__).resolve().parent
    venv_dir = repo_root / ".venv"
    venv_python = venv_dir / "bin" / "python"

    # Do not call .resolve() on venv_python: venv binaries symlink to system python3
    # and rely on argv[0] / pyvenv.cfg to activate the virtual environment.
    if venv_python.is_file() and Path(sys.prefix).resolve() != venv_dir.resolve():
        # Re-executes the current script under the repository .venv Python without a shell.
        os.execv(
            str(venv_python),
            [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]],
        )  # nosec B606

    print(
        f"Error: missing required Python packages ({', '.join(missing)}). "
        "Create/activate .venv and run: pip install -r requirements.txt",
        file=sys.stderr,
    )
    sys.exit(1)


def main() -> int:
    _ensure_runtime_dependencies()
    from szu_charts.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
