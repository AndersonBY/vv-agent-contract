#!/usr/bin/env python3
"""Extract the W5 network and durable-store observations emitted by focused pytest."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree

from contractctl import (
    ContractError,
    load_json,
    sha256_file,
    strict_json_loads,
    write_json,
)


CAPTURE = Path("fixtures/gateway_w5_producer/topology.json")
SOURCE_FILES = ("draft-source.json", "manifest.json", "pytest.xml")
MODULE = "tests.gateway.test_distributed_gateway"
NODE = "tests/gateway/test_distributed_gateway.py::test_distributed_gateway_reconnect_and_worker_takeover"
TRANSPORTS = ("websocket", "sse")
COLUMNS = {
    "transport",
    "postgres_server_version_num",
    "gateway_processes",
    "worker_processes",
    "client_processes",
    "worker_a_signal",
    "exit_status",
    "schedule",
    "lease_ms",
    "cut_cursor",
    "resume_cursor",
    "writer_epochs",
    "durable_event_count",
    "dropped_wake",
    "worker_b_live_gap",
    "cross_tenant_old_cursor_rejected",
    "effect_rows",
}
REVISIONS = (
    "contract_source_revision",
    "contract_source_tree",
    "python_revision",
    "python_locked_contract_revision",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(f"W5 producer capture: {message}")


def hex_digest(value: object, length: int) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None
    )


def validate_capture(capture: dict) -> int:
    require(
        capture["schema_version"] == "vv-agent.gateway-w5-producer-capture.v1"
        and capture["contract_version"] == "44.2.0"
        and capture["status"] == "producer-captured"
        and capture["observation"] == "pytest-gateway-topology-property",
        "format and observation provenance",
    )
    source = capture["provenance"]
    artifacts = source["source_artifacts_sha256"]
    require(
        source["profile"] == "p5-unpublished-source-focused"
        and source["adoption_evidence"] is False
        and all(hex_digest(source[field], 40) for field in REVISIONS)
        and source["contract_source_revision"]
        != source["python_locked_contract_revision"]
        and hex_digest(source["source_fixture_manifest_sha256"], 64)
        and set(artifacts) == set(SOURCE_FILES)
        and all(hex_digest(digest, 64) for digest in artifacts.values()),
        "source revisions and artifact digests",
    )
    cases = capture["cases"]
    require(set(cases) == set(TRANSPORTS), "transport inventory")
    for transport, case in cases.items():
        observed = case["observed"]
        require(
            case["pytest_node"] == f"{NODE}[{transport}]"
            and set(observed) == COLUMNS
            and observed["transport"] == transport,
            f"{transport}: source node or observed fields",
        )
        cut, resumed = observed["cut_cursor"], observed["resume_cursor"]
        for cursor in (cut, resumed):
            require(
                set(cursor) == {"threadId", "seq", "offset", "recordDigest"}
                and cursor["threadId"] == "distributed-w5"
                and type(cursor["seq"]) is int
                and cursor["seq"] > 0
                and type(cursor["offset"]) is int
                and cursor["offset"] > 0
                and hex_digest(cursor["recordDigest"], 64),
                f"{transport}: invalid captured cursor",
            )
        require(
            resumed == {**cut, "offset": cut["offset"] + 1},
            f"{transport}: mid-record resume cursor",
        )
        counts = [
            observed[key]
            for key in (
                "gateway_processes",
                "worker_processes",
                "client_processes",
                "durable_event_count",
                "effect_rows",
            )
        ]
        require(
            all(type(value) is int for value in counts)
            and counts == [2, 2, 1, 21, 1]
            and type(observed["postgres_server_version_num"]) is int
            and observed["postgres_server_version_num"] // 10000 == 17
            and observed["worker_a_signal"] == "SIGKILL"
            and observed["lease_ms"] == 8000
            and observed["schedule"]
            == (
                "model-preview / durable-mid-record-disconnect / effect-commit / SIGKILL / lease-expiry / model-preview"
            )
            and observed["exit_status"]
            == {
                "gateway_a": 0,
                "gateway_b": 0,
                "worker_a": -9,
                "worker_b": 0,
                "client": 0,
            },
            f"{transport}: real topology, clean exits and durable counts",
        )
        epochs = observed["writer_epochs"]
        require(
            isinstance(epochs, list) and len(epochs) == 2,
            f"{transport}: expected two writer epochs",
        )
        before, after = epochs
        require(
            type(before) is int
            and type(after) is int
            and 0 < before == after - 1
            and observed["dropped_wake"] is True
            and observed["cross_tenant_old_cursor_rejected"] is True
            and observed["worker_b_live_gap"]
            == {"omitted_utf8_bytes": len("接手".encode()), "preview": "🌊"},
            f"{transport}: lease takeover, wake loss, UTF-8 gap or tenant isolation",
        )
    return len(cases)


def extract_capture(focused: Path) -> dict:
    source = load_json(focused / "draft-source.json")
    manifest = load_json(focused / "manifest.json")
    digests = {name: sha256_file(focused / name) for name in SOURCE_FILES}
    require(
        source["source_verified"] is True
        and source["published"] is False
        and source["checkout_clean_after"] is True
        and source["checkout_removed"] is True
        and source["candidate_sha"] == source["checkout_sha"]
        and source["python_sha"] == manifest["python_sha"]
        and source["python_locked_contract_sha"] == manifest["contract_sha"]
        and source["pytest_exit"]
        == manifest["pytest_exit"]
        == manifest["exit_code"]
        == 0
        and manifest["state"] == "passed"
        and [row["sha256"] for row in manifest["files"] if row["path"] == "pytest.xml"]
        == [digests["pytest.xml"]],
        "focused run provenance, status or JUnit digest",
    )
    xml = ElementTree.parse(focused / "pytest.xml")
    cases = {}
    for transport in TRANSPORTS:
        node = f"{NODE}[{transport}]"
        name = node.split("::", 1)[1]
        matches = [
            case
            for case in xml.iter("testcase")
            if case.get("classname") == MODULE and case.get("name") == name
        ]
        require(
            len(matches) == 1
            and not any(
                child.tag in {"failure", "error", "skipped"} for child in matches[0]
            )
            and {"class": MODULE, "name": name, "outcome": "passed"}
            in manifest["cases"],
            f"{transport}: expected one passing topology case",
        )
        properties = matches[0].findall("properties/property[@name='gateway_topology']")
        require(len(properties) == 1, f"{transport}: expected one topology property")
        cases[transport] = {
            "pytest_node": node,
            "observed": strict_json_loads(properties[0].attrib["value"]),
        }
    capture = {
        "schema_version": "vv-agent.gateway-w5-producer-capture.v1",
        "contract_version": source["version"],
        "status": "producer-captured",
        "observation": "pytest-gateway-topology-property",
        "provenance": {
            "profile": manifest["profile"],
            "adoption_evidence": False,
            "contract_source_revision": source["checkout_sha"],
            "contract_source_tree": source["checkout_tree"],
            "python_revision": source["python_sha"],
            "python_locked_contract_revision": source["python_locked_contract_sha"],
            "source_fixture_manifest_sha256": source["fixture_manifest_sha256"],
            "source_artifacts_sha256": digests,
        },
        "cases": cases,
    }
    validate_capture(capture)
    return capture


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "focused", type=Path, help="delivered Colab evidence/focused directory"
    )
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--output", type=Path)
    output.add_argument("--check", type=Path)
    args = parser.parse_args()
    capture = extract_capture(args.focused)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_json(args.output, capture)
    else:
        expected = json.dumps(capture, ensure_ascii=False, indent=2) + "\n"
        require(
            args.check.read_text(encoding="utf-8") == expected,
            "checked-in capture differs from the delivered evidence",
        )


if __name__ == "__main__":
    try:
        main()
    except (ContractError, ElementTree.ParseError, OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
