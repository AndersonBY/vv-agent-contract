from __future__ import annotations

import importlib.util
import os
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
    def test_slow_node_stacks_clear_before_next_test_and_preserve_failure(self) -> None:
        runner = Path(__file__).resolve().parents[1] / "scripts/conformance_pytest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pytest.ini").touch()
            (root / "child_case.py").write_text(
                "def test_child(pytestconfig):\n"
                "    assert all(type(p).__name__ != 'SlowTestDiagnostics' "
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
