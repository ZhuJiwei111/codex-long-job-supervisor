#!/usr/bin/env python3
"""Install the shared runtime without Codex, dependencies, or job-state changes."""
from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
SCRIPTS = {"durable.py", "mcp_server.py", "monitoring.py", "process_identity.py",
           "remote.py", "stages.py", "supervisor.py", "worker.py"}
ENTRYPOINTS = ("supervisor.py", "remote.py", "mcp_server.py")
LAUNCHER = '''#!/usr/bin/env python3
"""Resolve one installed release before importing or launching any runtime code."""
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
release = (root / "current").resolve(strict=True)
entry = release / "scripts" / Path(__file__).name
os.execv(sys.executable, [sys.executable, str(entry), *sys.argv[1:]])
'''


def payload(source: Path) -> tuple[str, dict[Path, bytes]]:
    version = json.loads((source / ".codex-plugin/plugin.json").read_text())["version"]
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", version):
        raise ValueError("invalid source release version")
    scripts = source / "scripts"
    if {p.name for p in scripts.glob("*.py")} != SCRIPTS:
        raise ValueError("source runtime script set is incomplete or changed")
    files = {Path("scripts") / name: (scripts / name).read_bytes() for name in sorted(SCRIPTS)}
    for relative, data in files.items():
        if (source / relative).is_symlink():
            raise ValueError(f"source runtime must be a regular file: {relative}")
        compile(data, str(relative), "exec")
    declared = [ast.literal_eval(node.value) for node in ast.parse(files[Path("scripts/durable.py")]).body
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "RELEASE_VERSION" for t in node.targets)]
    if declared != [version]:
        raise ValueError("runtime and plugin release versions differ")
    contracts = source / "skills/supervise-long-jobs"
    if not (contracts / "SKILL.md").is_file():
        raise ValueError("source observation contract is missing")
    for path in sorted(contracts.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"source contract must not be a symlink: {path}")
        if path.is_file():
            files[path.relative_to(source)] = path.read_bytes()
    return version, files


def verify_release(release: Path, files: dict[Path, bytes]) -> None:
    if release.is_symlink() or not release.is_dir():
        raise ValueError(f"expected an installed release directory: {release}")
    actual = {p.relative_to(release) for p in release.rglob("*")
              if p.is_file() and "__pycache__" not in p.parts}
    if actual != set(files) or any((release / p).is_symlink() or (release / p).read_bytes() != data
                                   for p, data in files.items()):
        raise ValueError(f"release {release.name} differs; publish a new version, never overwrite it")


def install(prefix: Path, source: Path = SOURCE, *, check: bool = False) -> dict:
    version, files = payload(source)
    prefix = prefix.expanduser().resolve()
    release = prefix / "releases" / version
    current = prefix / "current"
    launchers = {prefix / name: LAUNCHER.encode() for name in ENTRYPOINTS}
    if check:
        verify_release(release, files)
        if not current.is_symlink() or current.resolve(strict=True) != release.resolve(strict=True):
            raise ValueError(f"current does not select {version}")
        if any(p.is_symlink() or not p.is_file() or p.read_bytes() != data for p, data in launchers.items()):
            raise ValueError("stable runtime launcher is missing or differs")
    else:
        # Reuse the runtime's existing OS lock; this installer does not open a job store.
        sys.path.insert(0, str(source / "scripts"))
        from durable import file_lock
        prefix.mkdir(parents=True, exist_ok=True, mode=0o700)
        with file_lock(prefix / ".install.lock"):
            if current.exists() and not current.is_symlink():
                raise ValueError("current must be a runtime symlink")
            for path, data in launchers.items():
                if path.is_symlink() or (path.exists() and path.read_bytes() != data):
                    raise ValueError(f"refusing to replace an unknown launcher: {path}")
            releases = prefix / "releases"
            releases.mkdir(exist_ok=True, mode=0o700)
            if release.exists():
                verify_release(release, files)
            else:
                stage = Path(tempfile.mkdtemp(prefix=".install-", dir=releases))
                try:
                    for relative, data in files.items():
                        path = stage / relative
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                    verify_release(stage, files)
                    os.replace(stage, release)
                finally:
                    if stage.exists():
                        shutil.rmtree(stage)
            for path, data in launchers.items():
                if not path.exists():
                    descriptor, name = tempfile.mkstemp(prefix=".launcher-", dir=prefix)
                    try:
                        with os.fdopen(descriptor, "wb") as handle:
                            handle.write(data)
                        os.replace(name, path)
                    finally:
                        if os.path.exists(name):
                            os.unlink(name)
            # Directory contents and launchers are ready before the single activation step.
            with tempfile.TemporaryDirectory(prefix=".activate-", dir=prefix) as directory:
                temporary = Path(directory) / "current"
                temporary.symlink_to(Path("releases") / version, target_is_directory=True)
                os.replace(temporary, current)
    return {"version": version, "prefix": str(prefix), "scripts": str(current / "scripts"),
            "release": str(release), "checked": check}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / ".local/lib/long-job-supervisor")
    parser.add_argument("--check", action="store_true", help="verify this source against the selected installation without writing")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.prefix, check=args.check), ensure_ascii=False))
    except (OSError, ValueError, KeyError, SyntaxError) as error:
        parser.exit(1, f"runtime installation failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
