from __future__ import annotations

import importlib.util
import os
import select
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


@unittest.skipUnless(
    importlib.util.find_spec("pytest"),
    "requires the implementation's pytest environment",
)
class SlowTestDiagnosticsTests(unittest.TestCase):
    def test_shard_failure_reaches_foreground_before_shard_finishes(self) -> None:
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pytest.ini").touch()
            (root / "test_sample.py").write_text(
                textwrap.dedent("""\
                from pathlib import Path
                import time

                def test_failure():
                    assert False, 'deliberate failure'

                def test_following():
                    deadline = time.monotonic() + 10
                    while not Path("release").exists():
                        assert time.monotonic() < deadline
                        time.sleep(0.05)
                """)
            )
            run_shard = textwrap.dedent(f"""\
                import os
                from pathlib import Path
                import sys

                sys.path.insert(0, {str(scripts)!r})
                import cross_repository_conformance as gate

                gate.TIMED_PYTEST = [sys.executable, "-P", {str(scripts / "conformance_pytest.py")!r}, "30", "-vv"]
                failures = []
                gate.run_parallel_shards(
                    Path.cwd(), os.environ.copy(), {{"assignments": [["test_sample.py"]]}},
                    Path.cwd(), test_failures=failures,
                )
                assert failures == ["pytest shard 0 failed with exit code 1"], failures
                """)
            env = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")}
            env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
            with subprocess.Popen(
                [sys.executable, "-c", run_shard], cwd=root, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ) as process:
                assert process.stderr is not None
                observed = b""
                try:
                    while b"AssertionError: deliberate failure" not in observed:
                        self.assertTrue(select.select([process.stderr], [], [], 5)[0], observed)
                        chunk = os.read(process.stderr.fileno(), 4096)
                        self.assertTrue(chunk, observed)
                        observed += chunk
                    self.assertIn(b"Conformance failure during call: test_sample.py::test_failure", observed)
                    self.assertIsNone(process.poll())
                finally:
                    (root / "release").touch()
                    stdout, stderr = process.communicate(timeout=20)
            self.assertEqual(process.returncode, 0, (stdout, observed + stderr))
            shard_log = (root / "pytest-shard-0.log").read_text()
            self.assertIn("AssertionError: deliberate failure", shard_log)
            self.assertIn("test_sample.py::test_following PASSED", shard_log)

    def test_slow_node_stacks_clear_before_next_test_and_preserve_failure(self) -> None:
        runner = Path(__file__).resolve().parents[1] / "scripts/conformance_pytest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pytest.ini").touch()
            (root / "child_case.py").write_text(
                "def test_child(pytestconfig):\n"
                "    assert all(type(p).__name__ != 'ConformanceDiagnostics' "
                "for p in pytestconfig.pluginmanager.get_plugins())\n"
            )
            (root / "test_sample.py").write_text(
                textwrap.dedent("""\
                import faulthandler
                import subprocess
                import sys
                import threading
                import time

                def test_quick():
                    assert faulthandler.is_enabled()

                def test_slow():
                    time.sleep(0.5)
                    subprocess.run([sys.executable, '-m', 'pytest', '-q', 'child_case.py'], check=True)

                def test_following():
                    timers = [t for t in threading.enumerate() if isinstance(t, threading.Timer)]
                    assert len(timers) == 1

                def test_failure():
                    assert False, 'deliberate failure'
                """)
            )
            run = subprocess.run(
                [sys.executable, "-P", str(runner), "0.25", "-vv", "test_sample.py"],
                cwd=root,
                env={k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")},
                text=True,
                capture_output=True,
                timeout=30,
            )
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertIn("test_sample.py::test_following PASSED", run.stdout)
        self.assertIn("test_sample.py::test_slow PASSED", run.stdout)
        self.assertIn("deliberate failure", run.stdout)
        slow_headers = [
            line
            for line in run.stderr.splitlines()
            if line.startswith("Slow conformance test")
        ]
        self.assertEqual(
            slow_headers,
            ["Slow conformance test after 0.25s: test_sample.py::test_slow"],
        )
        self.assertIn("in test_slow", run.stderr)
