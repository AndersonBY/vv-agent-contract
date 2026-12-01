"""Run one conformance pytest process, printing stacks after a test exceeds the given seconds."""

from __future__ import annotations

import os
import sys
import threading
import traceback


def main() -> int:
    import pytest

    delay = float(sys.argv[1])
    # Keep diagnostics in the shard log even while pytest captures a passing test.
    with os.fdopen(os.dup(2), "w", encoding="utf-8", errors="backslashreplace") as log:

        def dump_stacks(nodeid: str) -> None:
            print(f"Slow conformance test after {delay:g}s: {nodeid}", file=log)
            for ident, frame in sys._current_frames().items():
                if ident != threading.get_ident():
                    print(f"Thread 0x{ident:x}:", file=log)
                    traceback.print_stack(frame, file=log)
            log.flush()

        class ConformanceDiagnostics:
            def pytest_runtest_logreport(self, report):
                if report.failed:
                    print(f"Conformance failure during {report.when}: {report.nodeid}", file=log)
                    print(report.longrepr, file=log, flush=True)

            @pytest.hookimpl(wrapper=True)
            def pytest_runtest_protocol(self, item):
                timer = threading.Timer(delay, dump_stacks, (item.nodeid,))
                timer.daemon = True
                timer.start()
                try:
                    return (yield)
                finally:
                    timer.cancel()
                    timer.join()

        # Keep pytest's fatal-signal handler and replace only its timed C dump.
        return pytest.main(
            ["-o", "faulthandler_timeout=0", *sys.argv[2:]],
            plugins=[ConformanceDiagnostics()],
        )


if __name__ == "__main__":
    raise SystemExit(main())
