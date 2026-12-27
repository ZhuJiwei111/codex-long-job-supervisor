from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runtime_installer", PLUGIN / "install_runtime.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class RuntimeInstallationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="pljs-install-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / "source"
        for name in ("scripts", "skills", ".codex-plugin"):
            shutil.copytree(PLUGIN / name, self.source / name, ignore=shutil.ignore_patterns("__pycache__"))
        self.prefix = self.root / "installed"
        self.environment = dict(os.environ, PLJS_STATE_ROOT=str(self.root / "state"), PYTHONDONTWRITEBYTECODE="1")

    def cli(self, *args):
        result = subprocess.run([sys.executable, str(self.prefix / "supervisor.py"), *args],
                                cwd=self.root, env=self.environment, text=True,
                                capture_output=True, timeout=15, check=False)
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout)

    def next_version(self):
        path = self.source / ".codex-plugin/plugin.json"
        manifest = json.loads(path.read_text())
        previous = manifest["version"]
        manifest["version"] = "0.6.10+test.next"
        path.write_text(json.dumps(manifest))
        durable = self.source / "scripts/durable.py"
        durable.write_text(durable.read_text().replace(previous, manifest["version"]))

    def test_install_is_independent_idempotent_and_check_is_read_only(self):
        first = installer.install(self.prefix, self.source)
        current = (self.prefix / "current").lstat().st_mtime_ns
        installer.install(self.prefix, self.source, check=True)
        self.assertEqual(current, (self.prefix / "current").lstat().st_mtime_ns)
        second = installer.install(self.prefix, self.source)
        self.assertEqual(first, second)
        self.assertTrue((Path(first["release"]) / "skills/supervise-long-jobs/SKILL.md").is_file())
        shutil.rmtree(self.source)
        self.assertIn("monitors", self.cli("capabilities"))
        self.assertFalse((self.root / "state").exists())

    def test_same_version_drift_and_missing_source_do_not_replace_current(self):
        first = installer.install(self.prefix, self.source)
        durable = self.source / "scripts/durable.py"
        durable.write_text(durable.read_text() + "\n# changed source\n")
        with self.assertRaisesRegex(ValueError, "never overwrite"):
            installer.install(self.prefix, self.source)
        self.assertEqual(Path(first["release"]), (self.prefix / "current").resolve())
        self.assertNotIn(b"changed source", (Path(first["release"]) / "scripts/durable.py").read_bytes())
        (self.source / "scripts/worker.py").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            installer.install(self.prefix, self.source)
        self.assertEqual(Path(first["release"]), (self.prefix / "current").resolve())

    def test_failed_release_publish_preserves_previous_selection(self):
        first = installer.install(self.prefix, self.source)
        self.next_version()
        replace = os.replace

        def fail_publish(source, destination):
            if Path(destination).name == "0.6.10+test.next":
                raise OSError("simulated publish interruption")
            return replace(source, destination)

        with patch.object(installer.os, "replace", fail_publish):
            with self.assertRaisesRegex(OSError, "publish interruption"):
                installer.install(self.prefix, self.source)
        self.assertEqual(Path(first["release"]), (self.prefix / "current").resolve())
        self.assertEqual([Path(first["release"])], list((self.prefix / "releases").iterdir()))

    def test_existing_worker_and_job_survive_runtime_selection_change(self):
        first = installer.install(self.prefix, self.source)
        gate = self.root / "finish"
        command = ('from pathlib import Path; import time; '
                   'p=Path("runs"); p.write_text(p.read_text()+"1" if p.exists() else "1"); '
                   '\nwhile not Path("finish").exists(): time.sleep(.02)\n'
                   'Path("result").write_text("complete")')
        target = self.root / "target.py"
        target.write_text(command)
        started = self.cli("start", "--name", "runtime-upgrade-check", "--cwd", str(self.root),
                           "--", sys.executable, str(target))
        job_id = started["job_id"]
        registration = json.loads((self.root / "state/jobs" / job_id / "job.json").read_text())
        try:
            self.assertEqual(str(Path(first["release"]) / "scripts/supervisor.py"), registration["supervisor_path"])
            self.next_version()
            second = installer.install(self.prefix, self.source)
            self.assertNotEqual(first["release"], second["release"])
            self.assertTrue(Path(first["release"]).is_dir())
            observed = self.cli("status", job_id)
            self.assertEqual(job_id, observed["job_id"])
            self.assertEqual(registration, json.loads((self.root / "state/jobs" / job_id / "job.json").read_text()))
        finally:
            gate.touch()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                observed = self.cli("status", job_id)
                if observed["status"] == "completed":
                    break
                time.sleep(.05)
            self.assertEqual("completed", observed["status"])
            self.assertEqual("complete", (self.root / "result").read_text())
            self.assertEqual("1", (self.root / "runs").read_text())
            self.cli("ack", job_id, str(observed["pending_event"]["event_id"]))
            self.cli("clean", job_id)


if __name__ == "__main__":
    unittest.main()
