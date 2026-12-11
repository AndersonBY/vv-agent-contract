#!/usr/bin/env python3
"""Run the cross-repository conformance gate locally and in CI.

The local and GitHub Actions paths deliberately share this runner so that the
test collection, shard assignment, database settings, and gate commands cannot
drift independently. Launch the runner with the Python in scripts/.python-version.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree


FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
PLAN_SHA = re.compile(r"^[0-9a-f]{64}$")
POSTGRES_USER = "vv_agent"
POSTGRES_PASSWORD = "vv_agent_test"
POSTGRES_DATABASE = "vv_agent_test"
POSTGRES_IMAGE = "postgres:17"
POSTGRES_SHM_SIZE = "1g"
PYTHON_VERSION = Path(__file__).with_name(".python-version").read_text(encoding="ascii").strip()
TIMED_PYTEST = [
    "uv", "run", "--no-sync", "--python", PYTHON_VERSION, "python", "-P",
    str(Path(__file__).resolve().with_name("conformance_pytest.py")), "120",
    "--strict-markers", "-vv", "-k", "not simulation_smoke",
]
HISTORICAL_READER_VERSION = "0.36.0"
PYTEST_SHARDS = 4
PROCESS_TERMINATION_GRACE_SECONDS = 2.0
W5_PROJECT = Path("typescript/gateway-client")
W5_SCHEMA = "gateway_w5.schema.json"
W5_VECTORS = "gateway_w5.json"
W5_REDIS_URL = "VV_AGENT_TEST_REDIS_URL"
W5_NODE_PROJECT = "VV_AGENT_TEST_GATEWAY_NODE_PROJECT"
W5_REDIS_NODE = "tests/gateway/test_bus.py::test_optional_redis_bus_uses_real_pubsub"
W5_TOPOLOGY_NODES = {
    f"tests/gateway/test_distributed_gateway.py::test_distributed_gateway_reconnect_and_worker_takeover[{transport}]": transport
    for transport in ("websocket", "sse")
}
W5_REQUIRED_NODES = {W5_REDIS_NODE, *W5_TOPOLOGY_NODES}
SERIAL_FILES = (
    "tests/session/test_admission_heartbeat.py",
    "tests/session/test_capacity.py",
    "tests/session/test_dispatch.py",
    "tests/session/test_lease_latch_order.py",
    "tests/session/test_model_selection.py",
    "tests/session/test_model_rejection_native.py",
    "tests/session/test_model_rejection_retry_policy.py",
    # This file compares process-wide file descriptor, socket and thread counts.
    "tests/test_model_rejection_lifecycle.py",
    "tests/session/test_session_kernel_fixtures.py",
    "tests/session/test_tools_control_parity.py",
    "tests/session/test_children.py",
    "tests/session/test_w4_cursor_worker.py",
    "tests/session/test_recovery_matrix.py",
    "tests/test_agent_as_tool_scope.py",
    "tests/test_app_server_second_review.py",
    "tests/test_handoffs.py",
    "tests/test_interactive_session_api.py",
    "tests/test_kernel_driver_provider_hydration.py",
    "tests/sim/test_simulation.py",
)
SERIAL_NODE_IDS = (
    "tests/session/test_app_server_tool_results.py::test_64mib_resource_pages_read_at_most_twice_the_retained_bytes[postgres]",
    "tests/session/test_tools_control_parity.py::test_background_unknown_stop_is_not_confirmed_parity",
)
SPLIT_FILES = {
    "tests/session/test_app_server_interactions.py",
    "tests/session/test_delegation_parity.py",
}
WAIT_DECLARATIONS_FILE = "tests/session/test_local_wait_declarations.py"
SQLITE_WAIT_PAGING_PREFIX = (
    f"{WAIT_DECLARATIONS_FILE}::test_local_declaration_preserves_inbox_paging_and_consumption_order[sqlite-"
)
# Whole-file moves measured on Python 112bb6a. Their benefit depends on the
# original shard layout, including the PostgreSQL wait declarations on shard 1.
SHARD_FILE_MOVES = (
    ("tests/session/test_capability_parity.py", 1, 2),
    ("tests/session/test_batch_children.py", 3, 0),
)


class GateError(RuntimeError):
    pass


def log(message: str) -> None:
    print(f"[conformance] {message}", flush=True)


def command_text(command: list[str]) -> str:
    redacted = []
    for value in command:
        if value.startswith(("POSTGRES_PASSWORD=", "PGPASSWORD=")):
            redacted.append("<redacted>")
            continue
        redacted.append(re.sub(r"(postgres(?:ql)?://[^:]+:)[^@]+(@)", r"\1<redacted>\2", value))
    return " ".join(redacted)


def check_exit_code(status: int, label: str, *, test_failures: list[str] | None = None) -> None:
    if status == 0:
        return
    message = f"{label} failed with exit code {status}"
    # Pytest reserves 1 for test failures. Interrupts, collection and runner
    # errors invalidate this run and should stop local diagnostics too.
    if status == 1 and test_failures is not None:
        test_failures.append(message)
        log(message)
        return
    raise GateError(message)


def run(
    command: list[str], *, cwd: Path, env: dict[str, str], label: str,
    test_failures: list[str] | None = None, clean_process_group: bool = False,
) -> None:
    log(f"{label}: {command_text(command)}")
    if clean_process_group:
        process = subprocess.Popen(command, cwd=cwd, env=env, text=True, start_new_session=True)
        try:
            status = process.wait()
        finally:
            stop_process_groups([process])
    else:
        status = subprocess.run(command, cwd=cwd, env=env).returncode
    check_exit_code(status, label, test_failures=test_failures)


def output(command: list[str], *, cwd: Path, env: dict[str, str], label: str) -> str:
    log(f"{label}: {command_text(command)}")
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    if result.returncode:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise GateError(f"{label} failed with exit code {result.returncode}")
    return result.stdout


def require_command(name: str) -> None:
    if shutil.which(name) is None:
        raise GateError(f"required command is unavailable: {name}")


def conformance_env(*, postgres_dsn: str | None = None) -> dict[str, str]:
    """Build the test environment shared by local and Actions runs.

    Developer shell settings such as PYTEST_ADDOPTS can silently change test
    collection or execution.  Actions does not provide those settings, so
    strip the known pytest/plugin overrides before adding the workflow values.
    """

    env = os.environ.copy()
    for name in (
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
        "VV_AGENT_CONFORMANCE_DIAGNOSTICS_FD",
        "PYTHONPATH",
        "VV_AGENT_TEST_POSTGRES_DSN",
        "PGHOST",
        "PGPORT",
        "PGUSER",
        "PGPASSWORD",
        "PGDATABASE",
        W5_REDIS_URL,
        W5_NODE_PROJECT,
        "REDISCLI_AUTH",
    ):
        env.pop(name, None)
    env.update(
        {
            "CI": "true",
            "UV_NO_SOURCES": "1",
            "UV_PYTHON": PYTHON_VERSION,
            "VV_AGENT_RUN_LIVE_TESTS": "0",
            "PYTEST_SHARDS": str(PYTEST_SHARDS),
            "TMPDIR": "/tmp",
            # Spawned workers can change TMPDIR. Keep verified vocabularies available to all of them.
            "TIKTOKEN_CACHE_DIR": str(Path.home() / ".cache" / "vv-agent-conformance" / "tiktoken"),
        }
    )
    if postgres_dsn is not None:
        env["VV_AGENT_TEST_POSTGRES_DSN"] = postgres_dsn
    return env


def verify_node22(*, cwd: Path, env: dict[str, str]) -> None:
    version = output(["node", "--version"], cwd=cwd, env=env, label="verify Node.js 22").strip()
    match = re.fullmatch(r"v(\d+)(?:\.\d+){0,2}", version)
    if match is None or match.group(1) != "22":
        raise GateError(f"Node.js version is {version!r}, expected major version 22")


def has_w5_fixtures(contract_root: Path) -> bool:
    fixtures = contract_root / "fixtures"
    schema = (fixtures / W5_SCHEMA).is_file()
    vectors = (fixtures / W5_VECTORS).is_file()
    if schema != vectors:
        raise GateError("the canonical W5 schema and vectors must both be present")
    return schema


def verify_python(command: list[str], *, cwd: Path, env: dict[str, str], label: str) -> None:
    version = output(
        [*command, "-c", "import platform; print(platform.python_version())"],
        cwd=cwd,
        env=env,
        label=f"verify {label} interpreter",
    ).strip()
    if version != PYTHON_VERSION:
        raise GateError(f"{label} interpreter reports {version}, expected {PYTHON_VERSION}")


def check_remote_revision(root: Path, expected: str, label: str, *, env: dict[str, str], main_only: bool) -> None:
    if main_only:
        advertised = output(
            ["git", "ls-remote", "--exit-code", "origin", "refs/heads/main"],
            cwd=root, env=env, label=f"verify {label} on origin/main",
        )
        if advertised.rstrip("\n") != f"{expected}\trefs/heads/main":
            raise GateError(f"{label} {expected} must be the tip of origin/main to record adoption")
        return
    advertised = output(["git", "ls-remote", "--heads", "--tags", "origin"], cwd=root, env=env, label=f"verify pushed {label}")
    if expected not in {line.split()[0] for line in advertised.splitlines() if line.split()}:
        raise GateError(f"{label} {expected} is not the tip of any branch or tag on origin")


def locked_artifact_url(python_root: Path) -> str:
    lock = json.loads((python_root / "contract.lock.json").read_text(encoding="utf-8"))
    artifact_url = lock.get("artifact_url")
    if not isinstance(artifact_url, str) or not artifact_url.startswith("https://"):
        raise GateError("contract.lock.json artifact_url must be an HTTPS URL")
    return artifact_url


def check_revision(root: Path, expected: str, label: str, *, allow_dirty: bool) -> None:
    if not FULL_SHA.fullmatch(expected):
        raise GateError(f"{label} must be a complete 40-character lowercase commit SHA")
    actual = output(["git", "rev-parse", "HEAD"], cwd=root, env=os.environ.copy(), label=f"read {label} HEAD").strip()
    if actual != expected:
        raise GateError(f"{label} HEAD is {actual}, expected {expected}")
    output(["git", "cat-file", "-e", f"{expected}^{{commit}}"], cwd=root, env=os.environ.copy(), label=f"verify {label} object")
    if not allow_dirty:
        dirty = output(["git", "status", "--porcelain"], cwd=root, env=os.environ.copy(), label=f"check {label} worktree")
        if dirty.strip():
            raise GateError(f"{label} worktree is dirty, so CI would test different bytes")


def postgres_env(dsn: str, base: dict[str, str]) -> dict[str, str]:
    parsed = urlparse(dsn)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise GateError("PostgreSQL DSN must use the postgres:// or postgresql:// scheme")
    if parsed.hostname != "127.0.0.1":
        raise GateError("PostgreSQL DSN must use the TCP loopback host 127.0.0.1")
    if parsed.port is None:
        raise GateError("PostgreSQL DSN must include a TCP port")
    if parsed.username != POSTGRES_USER or parsed.password != POSTGRES_PASSWORD:
        raise GateError("PostgreSQL DSN credentials do not match the CI service")
    if parsed.path.removeprefix("/") != POSTGRES_DATABASE:
        raise GateError("PostgreSQL DSN database does not match the CI service")
    env = dict(base)
    env["VV_AGENT_TEST_POSTGRES_DSN"] = dsn
    env["PGHOST"] = "127.0.0.1"
    env["PGUSER"] = POSTGRES_USER
    env["PGPASSWORD"] = POSTGRES_PASSWORD
    env["PGDATABASE"] = POSTGRES_DATABASE
    env["PGPORT"] = str(parsed.port)
    return env


class LocalPostgres:
    def __init__(self, env: dict[str, str]):
        self.env = env
        self.container = f"vv-agent-conformance-{os.getpid()}"
        self.dsn = ""

    def __enter__(self) -> dict[str, str]:
        require_command("docker")
        require_command("pg_isready")
        subprocess.run(["docker", "rm", "-f", self.container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run(
            [
                "docker",
                "run",
                "--detach",
                "--rm",
                "--name",
                self.container,
                "--env",
                f"POSTGRES_USER={POSTGRES_USER}",
                "--env",
                f"POSTGRES_PASSWORD={POSTGRES_PASSWORD}",
                "--env",
                f"POSTGRES_DB={POSTGRES_DATABASE}",
                "--shm-size",
                POSTGRES_SHM_SIZE,
                "--publish",
                "127.0.0.1::5432",
                POSTGRES_IMAGE,
            ],
            cwd=Path.cwd(),
            env=self.env,
            label="start PostgreSQL 17",
        )
        mapping = output(["docker", "port", self.container, "5432/tcp"], cwd=Path.cwd(), env=self.env, label="read PostgreSQL port")
        match = re.search(r":(\d+)\s*$", mapping.strip())
        if match is None:
            raise GateError(f"cannot parse Docker PostgreSQL port mapping: {mapping!r}")
        port = match.group(1)
        self.dsn = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@127.0.0.1:{port}/{POSTGRES_DATABASE}"
        self.env = postgres_env(self.dsn, self.env)
        for attempt in range(45):
            probe = subprocess.run(
                ["pg_isready", "-h", "127.0.0.1", "-p", port, "-U", POSTGRES_USER, "-d", POSTGRES_DATABASE],
                env=self.env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if probe.returncode == 0:
                return self.env
            if attempt == 44:
                raise GateError("PostgreSQL 17 did not become ready within 45 seconds")
            time.sleep(1)
        raise AssertionError("unreachable")

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        subprocess.run(["docker", "rm", "-f", self.container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def probe_postgres(env: dict[str, str], *, cwd: Path) -> None:
    result = output(
        [
            "psql",
            "-AtX",
            "-c",
            "SELECT current_user || '|' || current_database() || '|' || current_setting('server_version_num')",
        ],
        cwd=cwd,
        env=env,
        label="probe PostgreSQL TCP service",
    ).strip()
    expected_prefix = f"{POSTGRES_USER}|{POSTGRES_DATABASE}|"
    if not result.startswith(expected_prefix):
        raise GateError(f"PostgreSQL identity is {result!r}, expected {expected_prefix}<version>")
    try:
        version_num = int(result.removeprefix(expected_prefix))
    except ValueError as exc:
        raise GateError(f"PostgreSQL server version is malformed: {result!r}") from exc
    if not 170000 <= version_num < 180000:
        raise GateError(
            f"PostgreSQL server version is {version_num}, expected PostgreSQL 17 "
            "from the CI postgres:17 service. Use --start-postgres locally to reproduce it."
        )


def contract_checks(
    contract_root: Path,
    env: dict[str, str],
    contract_sha: str,
    artifact_root: Path,
    python312: str,
) -> Path:
    run([python312, "scripts/contractctl.py", "--root", ".", "validate"], cwd=contract_root, env=env, label="validate canonical contract")
    run(["node", "scripts/verify_jcs.mjs"], cwd=contract_root, env=env, label="verify canonical JCS")
    run([python312, "-m", "unittest", "discover", "-s", "tests"], cwd=contract_root, env=env, label="run contract tests")
    run(
        [
            python312,
            "scripts/contractctl.py",
            "--root",
            ".",
            "build",
            "--output-dir",
            str(artifact_root),
            "--revision",
            contract_sha,
        ],
        cwd=contract_root,
        env=env,
        label="build canonical contract",
    )
    artifacts = sorted(artifact_root.glob("vv-agent-contract-*.zip"))
    if len(artifacts) != 1:
        raise GateError(f"canonical contract build produced {len(artifacts)} zip artifacts")
    return artifacts[0]


def verify_w8_producer_capture(
    contract_root: Path,
    python_root: Path,
    env: dict[str, str],
    *,
    contract_sha: str,
    python_sha: str,
    python312: str,
) -> None:
    script = python_root / "scripts/capture_w8_producer.py"
    fixture = python_root / "tests/fixtures/producer/w8_audit_protocol.json"
    if not script.is_file() and not fixture.is_file():
        return
    if not script.is_file() or not fixture.is_file():
        raise GateError("W8 producer capture script and fixture must be shipped together")
    evidence = json.loads(fixture.read_text(encoding="utf-8"))
    provenance = evidence.get("provenance")
    if not isinstance(provenance, dict):
        raise GateError("W8 producer fixture is missing provenance")
    source_revision = provenance.get("source_revision")
    if not isinstance(source_revision, str) or not FULL_SHA.fullmatch(source_revision):
        raise GateError("W8 producer provenance source_revision is not a full SHA")
    source_tree = output(
        ["git", "rev-parse", f"{source_revision}^{{tree}}"],
        cwd=python_root,
        env=env,
        label="read W8 producer capture source tree",
    ).strip()
    if source_tree != provenance.get("source_tree"):
        raise GateError("W8 producer provenance source_tree does not match source_revision")
    ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source_revision, python_sha],
        cwd=python_root,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if ancestry.returncode != 0:
        raise GateError("W8 producer capture is not bound to the selected Python revision")
    lock = json.loads((python_root / "contract.lock.json").read_text(encoding="utf-8"))
    if (
        provenance.get("contract_version") != lock.get("contract_version")
        or provenance.get("contract_revision") != contract_sha
        or provenance.get("contract_fixture_manifest_sha256") != lock.get("fixture_manifest_sha256")
        or provenance.get("adoption_evidence") is not False
    ):
        raise GateError("W8 producer capture Contract provenance does not match the selected lock")
    with tempfile.NamedTemporaryFile(prefix="vv-agent-w8-capture-", suffix=".json") as capture:
        run(
            [
                "uv",
                "run",
                "--no-sync",
                "--python",
                PYTHON_VERSION,
                "python",
                str(script),
                "--output",
                capture.name,
                "--contract-repo",
                str(contract_root),
            ],
            cwd=python_root,
            env=env,
            label="capture W8 producer evidence",
        )
        captured = json.loads(Path(capture.name).read_text(encoding="utf-8"))
    if captured.get("provenance", {}).get("source_revision") != python_sha:
        raise GateError("W8 producer capture did not execute the selected Python revision")
    producer_tests = captured.get("producer_tests")
    if not isinstance(producer_tests, list) or len(producer_tests) != 4 or any(
        not isinstance(item, dict) or item.get("passed") is not True
        for item in producer_tests
    ):
        raise GateError("W8 producer capture does not contain four passing SQL producer nodes")


def python_preflight(
    contract_root: Path,
    python_root: Path,
    artifact: Path,
    env: dict[str, str],
    python312: str,
    *,
    contract_sha: str | None = None,
    python_sha: str | None = None,
) -> None:
    run(
        [python312, "scripts/contract_snapshot.py", "--repo-root", ".", "check", "--source", str(contract_root)],
        cwd=python_root,
        env=env,
        label="verify Python locked snapshot",
    )
    run(
        [python312, "scripts/contract_snapshot.py", "--repo-root", ".", "check", "--artifact", str(artifact)],
        cwd=python_root,
        env=env,
        label="verify built contract artifact",
    )
    run(
        [python312, "scripts/contract_snapshot.py", "--repo-root", ".", "check", "--artifact", locked_artifact_url(python_root)],
        cwd=python_root,
        env=env,
        label="verify published contract artifact",
    )
    sync = ["uv", "sync", "--locked", "--dev", "--extra", "s3"]
    if has_w5_fixtures(contract_root):
        sync.extend(["--extra", "gateway", "--extra", "postgres", "--extra", "gateway-redis"])
    run(sync, cwd=python_root, env=env, label="install locked Python gate dependencies")
    if contract_sha is not None and python_sha is not None:
        verify_w8_producer_capture(
            contract_root, python_root, env,
            contract_sha=contract_sha, python_sha=python_sha, python312=python312,
        )
    verify_python(
        ["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "python"],
        cwd=python_root,
        env=env,
        label="pytest project",
    )
    run(["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "ruff", "check", "."], cwd=python_root, env=env, label="run Python static lint")
    # The release workflow lets ty discover test-package roots. The pytest
    # PYTHONPATH would override that discovery and hide top-level test helpers.
    type_env = env.copy()
    type_env.pop("PYTHONPATH", None)
    run(["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "ty", "check"], cwd=python_root, env=type_env, label="run Python type check")
    run(
        [
            "timeout", "90s", "uv", "run", "--no-sync", "--python", PYTHON_VERSION, "python", "-c",
            "from tiktoken import get_encoding\nfor name in ('cl100k_base', 'o200k_base'):\n    get_encoding(name)",
        ],
        cwd=python_root,
        env=env,
        label="load hash-checked tokenizer vocabularies before timed tests",
    )
    historical_root = Path(tempfile.mkdtemp(prefix=f"vv-agent-{HISTORICAL_READER_VERSION}-", dir=os.environ.get("RUNNER_TEMP")))
    try:
        run(["uv", "venv", "--python", PYTHON_VERSION, str(historical_root)], cwd=python_root, env=env, label="create historical compatibility environment")
        historical_python = historical_root / "bin" / "python"
        verify_python([str(historical_python)], cwd=python_root, env=env, label="historical reader")
        run(
            [
                "uv", "pip", "sync", "--python", str(historical_python),
                "--require-hashes", "--only-binary", ":all:",
                str(contract_root / "scripts/historical-reader.requirements.txt"),
            ],
            cwd=python_root,
            env=env,
            label=f"install historical compatibility reader {HISTORICAL_READER_VERSION}",
        )
        env["VV_AGENT_0360_PYTHON"] = str(historical_python)
        run([python312, "scripts/check_repository_contracts.py"], cwd=python_root, env=env, label="verify repository contract boundaries")
        run(["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "ruff", "format", "--check", "."], cwd=python_root, env=env, label="verify Python formatting")
    except BaseException:
        shutil.rmtree(historical_root, ignore_errors=True)
        raise
    env["_VV_AGENT_HISTORICAL_ROOT"] = str(historical_root)


def test_plan(python_root: Path, env: dict[str, str]) -> dict[str, object]:
    missing_serial_files = [path for path in SERIAL_FILES if not (python_root / path).is_file()]
    if missing_serial_files:
        raise GateError(f"configured serial gate files are missing: {missing_serial_files}")
    collected = output(
        ["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "pytest", "--strict-markers", "--collect-only", "-q", "-k", "not simulation_smoke"],
        cwd=python_root,
        env=env,
        label="collect Python conformance tests",
    )
    node_ids = [line.strip() for line in collected.splitlines() if line.startswith("tests/") and "::" in line]
    if not node_ids:
        raise GateError("pytest collection produced no test nodes")
    parallel_node_ids = [
        node_id
        for node_id in node_ids
        if node_id.split("::", 1)[0] not in SERIAL_FILES and node_id not in SERIAL_NODE_IDS
    ]
    serial_node_ids = [
        node_id
        for node_id in node_ids
        if node_id in SERIAL_NODE_IDS and node_id.split("::", 1)[0] not in SERIAL_FILES
    ]
    missing_serial_nodes = [node_id for node_id in SERIAL_NODE_IDS if node_id not in node_ids]
    if missing_serial_nodes:
        raise GateError(f"configured serial gate node IDs were not collected: {missing_serial_nodes}")
    if not parallel_node_ids:
        raise GateError("parallel pytest collection produced no test nodes")
    grouped: dict[str, list[str]] = {}
    for node_id in parallel_node_ids:
        path = node_id.split("::", 1)[0]
        key = node_id if path in SPLIT_FILES else path
        grouped.setdefault(key, []).append(node_id)
    loads = [0] * PYTEST_SHARDS
    assignments = [[] for _ in range(PYTEST_SHARDS)]
    wait_declarations_shard = None
    for key, nodes in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])):
        shard = min(range(PYTEST_SHARDS), key=loads.__getitem__)
        assignments[shard].extend(nodes)
        loads[shard] += len(nodes)
        if key == WAIT_DECLARATIONS_FILE:
            wait_declarations_shard = shard
    if wait_declarations_shard is not None:
        # Each SQLite case has its own database. Keep heavy PostgreSQL cases together.
        source = assignments[wait_declarations_shard]
        sqlite_wait_paging = [node_id for node_id in source if node_id.startswith(SQLITE_WAIT_PAGING_PREFIX)]
        assignments[wait_declarations_shard] = [node_id for node_id in source if not node_id.startswith(SQLITE_WAIT_PAGING_PREFIX)]
        loads[wait_declarations_shard] -= len(sqlite_wait_paging)
        sqlite_shards = sorted(
            (shard for shard in range(PYTEST_SHARDS) if shard != wait_declarations_shard),
            key=loads.__getitem__,
        )
        # Keep both declaration modes for a slow entry point off the same shard.
        for index, node_id in enumerate(sorted(sqlite_wait_paging, key=lambda node_id: node_id.rsplit("-", 1)[-1])):
            shard = sqlite_shards[index % len(sqlite_shards)]
            assignments[shard].append(node_id)
            loads[shard] += 1
    if wait_declarations_shard == 1 and all(
        path in grouped and grouped[path][0] in assignments[source]
        for path, source, _ in SHARD_FILE_MOVES
    ):
        for path, source, target in SHARD_FILE_MOVES:
            nodes = grouped[path]
            start = assignments[source].index(nodes[0])
            del assignments[source][start : start + len(nodes)]
            target_nodes = assignments[target]
            paging_start = next(
                (index for index, node in enumerate(target_nodes) if node.startswith(SQLITE_WAIT_PAGING_PREFIX)),
                len(target_nodes),
            )
            target_nodes[paging_start:paging_start] = nodes
            loads[source] -= len(nodes)
            loads[target] += len(nodes)
    if any(not nodes for nodes in assignments):
        raise GateError(f"pytest shard assignment is empty: {loads}")
    serial_coverage = (
        node_id
        for node_id in node_ids
        if node_id.split("::", 1)[0] in SERIAL_FILES or node_id in SERIAL_NODE_IDS
    )
    assigned = Counter(node_id for nodes in assignments for node_id in nodes)
    assigned.update(serial_coverage)
    if len(assigned) != len(node_ids) or assigned != Counter(node_ids):
        raise GateError("pytest plan does not partition the collected test nodes exactly once")
    return {
        "pytest_shards": PYTEST_SHARDS,
        "node_ids": node_ids,
        "serial_files": list(SERIAL_FILES),
        "serial_node_ids": serial_node_ids,
        "assignments": assignments,
        "loads": loads,
    }


def plan_digest(plan: dict[str, object]) -> str:
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def stop_process_groups(processes: list[subprocess.Popen[str]]) -> None:
    # The group leader can exit before its pytest workers.
    groups = []
    for process in processes:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
        groups.append(process)
    deadline = time.monotonic() + PROCESS_TERMINATION_GRACE_SECONDS
    while groups:
        for process in groups.copy():
            process.poll()  # Reap the leader so it cannot keep the group alive.
            try:
                os.killpg(process.pid, 0)
            except ProcessLookupError:
                groups.remove(process)
        if not groups:
            break
        if time.monotonic() >= deadline:
            for process in groups:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            break
        time.sleep(0.05)
    for process in processes:
        process.wait(timeout=PROCESS_TERMINATION_GRACE_SECONDS)


def prepare_w5_client(contract_root: Path, python_root: Path, scratch: Path, env: dict[str, str]) -> dict[str, object]:
    require_command("npm")
    project = scratch / W5_PROJECT
    shutil.copytree(python_root / W5_PROJECT, project, ignore=shutil.ignore_patterns("dist", "node_modules", "generated"))
    generator = scratch / "scripts/generate_gateway_client.py"
    generator.parent.mkdir()
    shutil.copyfile(python_root / "scripts" / generator.name, generator)
    command = ["uv", "run", "--no-sync", "--python", PYTHON_VERSION, "python", str(generator)]
    lock = json.loads((python_root / "contract.lock.json").read_text(encoding="utf-8"))
    snapshot = python_root / lock["snapshot_path"] / W5_SCHEMA
    canonical = contract_root / "fixtures" / W5_SCHEMA
    run([*command, "--schema", str(snapshot)], cwd=python_root, env=env, label="generate W5 client from the locked snapshot")
    run([*command, "--schema", str(canonical), "--check"], cwd=python_root, env=env, label="verify generated W5 bytes against the canonical fixtures")
    package_lock = project / "package-lock.json"
    lock_digest = hashlib.sha256(package_lock.read_bytes()).hexdigest()
    run(["npm", "ci", "--no-audit", "--no-fund"], cwd=project, env=env, label="install locked W5 client dependencies")
    run(["npm", "test"], cwd=project, env=env, label="build and test the W5 Node client")
    if hashlib.sha256(package_lock.read_bytes()).hexdigest() != lock_digest or not (project / "dist/index.js").is_file():
        raise GateError("the W5 client build changed its package lock or did not produce dist/index.js")
    env[W5_NODE_PROJECT] = str(project)
    return {
        "node_version": output(["node", "--version"], cwd=project, env=env, label="record W5 Node.js version").strip(),
        "package_lock_sha256": lock_digest,
        "fixture_manifest_sha256": lock["fixture_manifest_sha256"],
        "canonical_fixture_sha256": {name: hashlib.sha256((canonical.parent / name).read_bytes()).hexdigest() for name in (W5_SCHEMA, W5_VECTORS)},
    }


@contextmanager
def local_w5_redis(scratch: Path, env: dict[str, str], evidence: dict[str, object]):
    require_command("redis-server")
    require_command("redis-cli")
    evidence["version"] = output(["redis-server", "--version"], cwd=scratch, env=env, label="record W5 Redis version").strip()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    password = secrets.token_hex(32)
    config = scratch / "redis.conf"
    config.write_text(
        f'bind 127.0.0.1\nport {port}\nprotected-mode yes\nrequirepass {password}\nsave ""\nappendonly no\n', encoding="ascii",
    )
    process = subprocess.Popen(
        ["redis-server", str(config)], cwd=scratch, env=env, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )
    try:
        def ping(client_env: dict[str, str]) -> str:
            try:
                return subprocess.run(
                    ["redis-cli", "--raw", "-h", "127.0.0.1", "-p", str(port), "PING"],
                    env=client_env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3,
                ).stdout.strip()
            except subprocess.TimeoutExpired:
                return ""

        deadline = time.monotonic() + 15
        while process.poll() is None and time.monotonic() < deadline:
            if ping({**env, "REDISCLI_AUTH": password}) == "PONG":
                break
            time.sleep(0.1)
        else:
            raise GateError("W5 Redis did not become ready over authenticated loopback TCP")
        if "NOAUTH" not in ping(env):
            raise GateError("W5 Redis did not reject an unauthenticated TCP request")
        evidence.update(authenticated_ping=True, unauthenticated_denied=True)
        env[W5_REDIS_URL] = f"redis://:{password}@127.0.0.1:{port}/0"
        yield password
    finally:
        env.pop(W5_REDIS_URL, None)
        stop_process_groups([process])
        with socket.socket() as probe:
            probe.settimeout(1)
            evidence["listener_closed"] = probe.connect_ex(("127.0.0.1", port)) != 0
        if not evidence["listener_closed"]:
            raise GateError("W5 Redis TCP port is still listening after cleanup")


def verify_w5_collection(plan: dict[str, object]) -> None:
    nodes = plan["node_ids"]
    assert isinstance(nodes, list)
    missing = W5_REQUIRED_NODES.difference(nodes)
    if missing:
        raise GateError("W5 required pytest nodes were not collected: " + ", ".join(sorted(missing)))


def w5_results(reports: Path) -> dict[str, object]:
    cases = {}
    for report in sorted(reports.glob("pytest-shard-*.xml")):
        try:
            cases_in_report = ElementTree.parse(report).iter("testcase")
        except ElementTree.ParseError as exc:
            raise GateError(f"invalid W5 JUnit report {report.name}") from exc
        for case in cases_in_report:
            node = f"{case.get('file')}::{case.get('name')}"
            if node not in W5_REQUIRED_NODES:
                continue
            if node in cases or any(case.find(outcome) is not None for outcome in ("skipped", "failure", "error")):
                raise GateError(f"W5 required pytest node did not pass exactly once: {node}")
            case_evidence: dict[str, object] = {"junit": report.name, "status": "passed"}
            if node in W5_TOPOLOGY_NODES:
                values = case.findall("properties/property[@name='gateway_topology']")
                try:
                    topology = json.loads(values[0].get("value", "")) if len(values) == 1 else None
                except ValueError as exc:
                    raise GateError(f"invalid W5 topology evidence: {node}") from exc
                if not isinstance(topology, dict) or topology.get("transport") != W5_TOPOLOGY_NODES[node]:
                    raise GateError(f"missing W5 topology evidence: {node}")
                case_evidence["gateway_topology"] = topology
            cases[node] = case_evidence
    if missing := W5_REQUIRED_NODES.difference(cases):
        raise GateError("W5 JUnit did not record required passes: " + ", ".join(sorted(missing)))
    return cases


def run_parallel_shards(
    python_root: Path, env: dict[str, str], plan: dict[str, object], log_root: Path, *,
    test_failures: list[str] | None = None, w5_reports: Path | None = None,
) -> None:
    assignments = plan["assignments"]
    assert isinstance(assignments, list)
    command = TIMED_PYTEST if test_failures is not None else [*TIMED_PYTEST, "-x"]
    processes: dict[int, tuple[subprocess.Popen[str], Path]] = {}
    # Keep the full pytest output in the shard log and forward failures to the runner's stderr.
    diagnostics_fd = os.dup(2)
    redis_url = env.get(W5_REDIS_URL)
    redis_password = urlparse(redis_url).password if redis_url else None
    redis_log = None
    try:
        for shard, nodes in enumerate(assignments):
            assert isinstance(nodes, list)
            shard_command = [*command, *nodes]
            if w5_reports is not None and W5_REQUIRED_NODES.intersection(nodes):
                shard_command.extend(["-o", "junit_family=legacy", "--junitxml", str(w5_reports / f"pytest-shard-{shard}.xml")])
            log_path = log_root / f"pytest-shard-{shard}.log"
            shard_env = {**env, "VV_AGENT_CONFORMANCE_DIAGNOSTICS_FD": str(diagnostics_fd)}
            pass_fds = (diagnostics_fd,)
            if w5_reports is not None and W5_REDIS_NODE in nodes:
                # Filter the Redis shard's failure output before forwarding it.
                redis_log = log_path
                shard_env.pop("VV_AGENT_CONFORMANCE_DIAGNOSTICS_FD")
                pass_fds = ()
            else:
                shard_env.pop(W5_REDIS_URL, None)
            with log_path.open("w") as handle:
                process = subprocess.Popen(
                    shard_command,
                    cwd=python_root,
                    env=shard_env,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                    pass_fds=pass_fds,
                )
                processes[shard] = (process, log_path)
            log(f"started pytest shard {shard} with {len(nodes)} test nodes")
        while processes:
            for shard, (process, log_path) in list(processes.items()):
                status = process.poll()
                if status is None:
                    continue
                if status:
                    details = log_path.read_text(errors="replace")
                    if redis_password and log_path == redis_log:
                        details = details.replace(redis_password, "[redacted]")
                    print(details[-12000:], file=sys.stderr)
                    check_exit_code(status, f"pytest shard {shard}", test_failures=test_failures)
                stop_process_groups([process])
                del processes[shard]
            if processes:
                time.sleep(0.25)
    finally:
        os.close(diagnostics_fd)
        try:
            stop_process_groups([process for process, _ in processes.values()])
        finally:
            if redis_password and redis_log is not None and redis_log.is_file():
                data = redis_log.read_bytes()
                redis_log.write_bytes(data.replace(redis_password.encode("ascii"), b"[redacted]"))


def run_w5_shards(
    contract_root: Path, python_root: Path, env: dict[str, str], plan: dict[str, object], log_root: Path,
    evidence_dir: Path, receipt: dict[str, object], *, test_failures: list[str] | None = None,
) -> None:
    evidence_dir.mkdir(parents=True)
    redis_evidence: dict[str, object] = {}
    receipt["redis"] = redis_evidence
    receipt["status"] = "failed"
    env = env.copy()
    try:
        with tempfile.TemporaryDirectory(prefix="vv-agent-gateway-") as directory:
            scratch = Path(directory)
            reports = scratch / "reports"
            reports.mkdir()
            receipt["client"] = prepare_w5_client(contract_root, python_root, scratch, env)
            with local_w5_redis(scratch, env, redis_evidence) as password:
                try:
                    run_parallel_shards(python_root, env, plan, log_root, test_failures=test_failures, w5_reports=reports)
                finally:
                    for report in reports.glob("pytest-shard-*.xml"):
                        data = report.read_bytes().replace(password.encode("ascii"), b"[redacted]")
                        (evidence_dir / report.name).write_bytes(data)
            receipt["nodes"] = w5_results(evidence_dir)
        receipt["status"] = "passed"
    finally:
        (evidence_dir / "gateway-w5.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_serial_gates(
    python_root: Path, env: dict[str, str], plan: dict[str, object], *, test_failures: list[str] | None
) -> None:
    serial_node_ids = plan["serial_node_ids"]
    assert isinstance(serial_node_ids, list)
    targets = [
        (path, f"run serial gate {index}/{len(SERIAL_FILES)} {path}")
        for index, path in enumerate(SERIAL_FILES, start=1)
    ]
    targets.extend((node_id, f"run serial gate {node_id}") for node_id in serial_node_ids)
    command = TIMED_PYTEST if test_failures is not None else [*TIMED_PYTEST, "-x"]
    for target, label in targets:
        run([*command, target], cwd=python_root, env=env, label=label, test_failures=test_failures)


def run_install_matrix(python_root: Path, env: dict[str, str]) -> None:
    with tempfile.TemporaryDirectory(prefix="vv-agent-wheel-constraints-") as directory:
        constraints = str(Path(directory) / "requirements.txt")
        run(
            [
                "uv", "export", "--locked", "--python", PYTHON_VERSION, "--no-dev",
                "--all-extras", "--no-emit-project", "--quiet", "--output-file", constraints,
            ],
            cwd=python_root,
            env=env,
            label="export locked wheel dependencies",
        )
        run(
            [
                "uv", "run", "--python", PYTHON_VERSION, "--no-project", "python", "scripts/install_matrix.py",
                "--build-constraints", str(Path(__file__).with_name("wheel-build.requirements.txt").resolve()),
            ],
            cwd=python_root,
            env={**env, "UV_CONSTRAINT": constraints},
            label="verify isolated install matrix",
        )


def run_remaining_gates(
    python_root: Path, env: dict[str, str], *, ci: bool, test_failures: list[str] | None = None
) -> None:
    smoke_env = dict(env)
    smoke_env["TMPDIR"] = "/dev/shm"
    smoke_env["VV_AGENT_SIM_SEEDS"] = "1000"
    smoke_env["VV_AGENT_SIM_WORKERS"] = "20"
    hosted = ci and env.get("GITHUB_ACTIONS") == "true"
    smoke_env["VV_AGENT_SIM_TIMING"] = "report" if hosted else "enforce"
    timeout = "300s" if hosted else "90s"
    run(
        [
            "timeout", f"--kill-after={PROCESS_TERMINATION_GRACE_SECONDS:g}s", timeout,
            "uv", "run", "--no-sync", "--python", PYTHON_VERSION, "pytest", "--strict-markers",
            "tests/sim", "-k", "smoke", "-q", "-s",
        ],
        cwd=python_root,
        env=smoke_env,
        label="run seeded simulation smoke",
        test_failures=test_failures,
        # timeout stops monitoring when uv exits, even if workers are still alive.
        clean_process_group=True,
    )
    run_install_matrix(python_root, env)


def write_summary(contract_root: Path, contract_sha: str, python_sha: str, digest: str, plan: dict[str, object]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path is None:
        return
    lines = [
        "## Cross-repository conformance",
        "",
        f"- Contract: `{contract_sha}`",
        f"- Python: `{python_sha}`",
        f"- Pytest plan: `{digest}`",
        f"- Collected tests: `{len(plan['node_ids'])}`",
    ]
    with Path(summary_path).open("a", encoding="utf-8") as summary:
        summary.write("\n".join(lines) + "\n")


def trigger_ci(args: argparse.Namespace, digest: str) -> None:
    require_command("gh")
    run(
        [
            "gh",
            "workflow",
            "run",
            "cross-repository.yml",
            "--repo",
            args.github_repo,
            "--ref",
            args.github_ref,
            "-f",
            f"contract_sha={args.contract_sha}",
            "-f",
            f"python_sha={args.python_sha}",
            "-f",
            f"preflight_plan_sha={digest}",
            "-f",
            f"record_verified={'true' if args.record_verified else 'false'}",
        ],
        cwd=Path.cwd(),
        env=os.environ.copy(),
        label="trigger gated GitHub Actions conformance",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-root", type=Path, default=Path("."))
    parser.add_argument("--python-root", type=Path, required=True)
    parser.add_argument("--contract-sha", required=True)
    parser.add_argument("--python-sha", required=True)
    parser.add_argument("--postgres-dsn")
    parser.add_argument("--start-postgres", action="store_true")
    parser.add_argument("--ci", action="store_true", help="run inside GitHub Actions without starting Docker")
    parser.add_argument("--allow-dirty", action="store_true", help="debug-only escape hatch; cannot trigger CI")
    parser.add_argument("--plan-file", type=Path)
    parser.add_argument("--expected-plan-sha")
    parser.add_argument("--w5-evidence-dir", type=Path, help="new output directory for W5 JUnit and the runtime receipt")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--trigger-ci", action="store_true")
    parser.add_argument("--github-repo", default="AndersonBY/vv-agent-contract")
    parser.add_argument("--github-ref", default="main")
    parser.add_argument("--record-verified", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    contract_root = args.contract_root.resolve()
    python_root = args.python_root.resolve()
    if args.ci and args.start_postgres:
        raise GateError("--ci and --start-postgres are mutually exclusive")
    if args.ci and args.allow_dirty:
        raise GateError("--ci cannot use --allow-dirty")
    if args.ci and args.trigger_ci:
        raise GateError("--ci cannot trigger another conformance workflow")
    if args.trigger_ci and args.allow_dirty:
        raise GateError("--trigger-ci requires clean Contract and Python worktrees")
    if args.trigger_ci and args.plan_only:
        raise GateError("--trigger-ci requires a complete local gate run")
    if args.record_verified and args.github_ref != "main":
        raise GateError("--record-verified requires --github-ref main")
    if args.ci and args.expected_plan_sha is None:
        raise GateError("--ci requires --expected-plan-sha")
    if args.expected_plan_sha is not None and not PLAN_SHA.fullmatch(args.expected_plan_sha):
        raise GateError("--expected-plan-sha must be a complete 64-character lowercase SHA-256 digest")
    check_revision(contract_root, args.contract_sha, "Contract", allow_dirty=args.allow_dirty)
    check_revision(python_root, args.python_sha, "Python", allow_dirty=args.allow_dirty)
    for command in ("git", "node", "psql", "uv", "timeout"):
        require_command(command)
    requested_dsn = args.postgres_dsn or os.environ.get("VV_AGENT_TEST_POSTGRES_DSN")
    env = conformance_env(postgres_dsn=requested_dsn)
    env.update(
        {
            "VV_AGENT_CONTRACT_SOURCE": str(contract_root),
            "PYTHONPATH": str(python_root),
        }
    )
    verify_node22(cwd=contract_root, env=env)
    python312 = sys.executable
    verify_python([python312], cwd=contract_root, env=env, label="conformance runner")
    if args.trigger_ci:
        check_remote_revision(contract_root, args.contract_sha, "Contract revision", env=env, main_only=args.record_verified)
        check_remote_revision(python_root, args.python_sha, "Python revision", env=env, main_only=args.record_verified)
    if args.start_postgres:
        postgres_context = LocalPostgres(env)
    else:
        dsn = env.get("VV_AGENT_TEST_POSTGRES_DSN")
        if not dsn:
            raise GateError("provide --postgres-dsn or VV_AGENT_TEST_POSTGRES_DSN")
        env = postgres_env(dsn, env)
        postgres_context = None
    log_root = Path(tempfile.mkdtemp(prefix="vv-agent-conformance-"))
    artifact_root = Path(tempfile.mkdtemp(prefix="vv-agent-contract-artifact-"))
    historical_root: str | None = None
    try:
        if postgres_context is not None:
            env = postgres_context.__enter__()
        probe_postgres(env, cwd=contract_root)
        artifact = contract_checks(contract_root, env, args.contract_sha, artifact_root, python312)
        python_preflight(
            contract_root, python_root, artifact, env, python312,
            contract_sha=args.contract_sha, python_sha=args.python_sha,
        )
        historical_root = env.pop("_VV_AGENT_HISTORICAL_ROOT", None)
        plan = test_plan(python_root, env)
        w5 = has_w5_fixtures(contract_root)
        if w5:
            verify_w5_collection(plan)
        digest = plan_digest(plan)
        log(f"pytest plan digest: {digest}")
        if args.expected_plan_sha is not None and digest != args.expected_plan_sha:
            raise GateError(f"pytest plan digest {digest} does not match local preflight {args.expected_plan_sha}")
        if args.plan_file:
            args.plan_file.parent.mkdir(parents=True, exist_ok=True)
            args.plan_file.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
        if args.plan_only:
            return 0
        test_failures: list[str] | None = None if args.ci else []
        run_remaining_gates(python_root, env, ci=args.ci, test_failures=test_failures)
        run_serial_gates(python_root, env, plan, test_failures=test_failures)
        if w5:
            evidence_dir = args.w5_evidence_dir or log_root / "gateway-w5"
            receipt = {"contract_sha": args.contract_sha, "python_sha": args.python_sha, "pytest_plan_sha": digest}
            run_w5_shards(contract_root, python_root, env, plan, log_root, evidence_dir, receipt, test_failures=test_failures)
        else:
            run_parallel_shards(python_root, env, plan, log_root, test_failures=test_failures)
        if test_failures:
            raise GateError("local pytest failures:\n" + "\n".join(test_failures))
        write_summary(contract_root, args.contract_sha, args.python_sha, digest, plan)
        log(f"local-equivalent conformance passed for Contract {args.contract_sha} and Python {args.python_sha}")
        if args.trigger_ci:
            trigger_ci(args, digest)
        return 0
    finally:
        if postgres_context is not None:
            postgres_context.__exit__(None, None, None)
        if historical_root is not None:
            shutil.rmtree(historical_root, ignore_errors=True)
        shutil.rmtree(artifact_root, ignore_errors=True)
        log_root_path = log_root
        if log_root_path.exists():
            log(f"conformance logs: {log_root_path}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except GateError as exc:
        print(f"[conformance] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
