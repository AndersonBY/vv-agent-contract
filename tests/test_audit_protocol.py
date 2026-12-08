from __future__ import annotations

import base64
import copy
import hashlib
import json
import struct
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def jcs_bytes(value: object) -> bytes:
    encoded = json.dumps([value], ensure_ascii=False, separators=(",", ":")) + "\n"
    result = subprocess.run(
        ["node", str(ROOT / "scripts/verify_jcs.mjs"), "--canonicalize"],
        input=encoded.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return base64.b64decode(json.loads(result.stdout)[0], validate=True)


def initial_chain(tenant_id: str, session_id: str) -> str:
    def lp(value: str) -> bytes:
        encoded = value.encode("utf-8")
        return struct.pack(">I", len(encoded)) + encoded

    return hashlib.sha256(b"vv-agent/S1" + lp(tenant_id) + lp(session_id)).hexdigest()


def next_chain(previous: str, seq: int, record_digest: str) -> str:
    return hashlib.sha256(
        bytes.fromhex(previous) + struct.pack(">Q", seq) + bytes.fromhex(record_digest)
    ).hexdigest()


class AuditProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads((ROOT / "fixtures/audit_protocol.json").read_text())
        cls.schema = json.loads((ROOT / "fixtures/audit_protocol.schema.json").read_text())

    def test_public_api_inventory_declares_audit_surfaces(self) -> None:
        inventory = json.loads((ROOT / "fixtures/public_api.json").read_text())
        self.assertEqual(inventory["contract"], "vv-agent-public-api-v16")
        capabilities = {
            capability["id"]: capability
            for domain in inventory["domains"]
            for capability in domain.get("capabilities", [])
        }
        for capability_id, target in {
            "audit.sink": "vv_agent.session.audit.AuditSink",
            "audit.jsonl_sink": "vv_agent.session.audit.JsonlAuditSink",
            "audit.http_sink": "vv_agent.session.audit.HttpAuditSink",
            "audit.verify_chain": "vv_agent.session.audit.verify_audit_chain",
            "audit.deliver": "vv_agent.session.audit.deliver_audit",
        }.items():
            self.assertEqual(capabilities[capability_id]["python"], target)
        surfaces = {surface["id"]: surface for surface in inventory["surfaces"]}
        self.assertEqual(surfaces["audit_sink"]["python_target"], capabilities["audit.sink"]["python"])
        self.assertEqual(surfaces["audit_verify_chain"]["python_target"], "vv_agent.session.audit")
        self.assertEqual(surfaces["audit_deliver"]["python_target"], "vv_agent.session.audit")

    def test_fixture_declares_durable_consumer_and_both_sinks(self) -> None:
        self.assertEqual(self.fixture["consumer"]["name"], "audit")
        self.assertEqual(self.fixture["consumer"]["delivery"], "at_least_once")
        self.assertEqual(self.fixture["consumer"]["cursor_ack"], "after_sink_accept")
        self.assertEqual(self.fixture["consumer"]["deduplication_key"], ["session_id", "seq"])
        self.assertFalse(self.fixture["consumer"]["requires_execution_lease"])
        self.assertEqual(self.fixture["sinks"]["jsonl"]["durability_before_ack"], "flush_and_fsync")
        self.assertEqual(self.fixture["sinks"]["http"]["ack_status"], "authenticated_2xx")

    def test_events_have_stable_canonical_bytes_and_chain(self) -> None:
        events = self.fixture["events"]
        previous = None
        for case in events[:2]:
            event = case["event"]
            raw = jcs_bytes(event)
            self.assertEqual(base64.b64encode(raw).decode(), case["canonical_bytes_base64"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), case["event_digest"])
            self.assertEqual(event["record_digest"], chr(96 + event["seq"]) * 64)
            expected = initial_chain(event["tenant_id"], event["session_id"]) if event["seq"] == 1 else previous
            self.assertEqual(event["chain_digest"], next_chain(expected, event["seq"], event["record_digest"]))
            previous = event["chain_digest"]
            self.assertIn("record_kind", event)
        self.assertEqual(events[1]["event"]["policy"]["policy_digest"], "a" * 64)

    def test_chain_mismatch_is_rejected_without_cursor_advance(self) -> None:
        case = next(case for case in self.fixture["events"] if case["name"] == "chain_mismatch")
        event = case["event"]
        expected = next_chain(
            initial_chain(event["tenant_id"], event["session_id"]),
            event["seq"],
            event["record_digest"],
        )
        self.assertNotEqual(event["chain_digest"], expected)
        self.assertFalse(case["accepted"])
        conflict = next(case for case in self.fixture["delivery_cases"] if case["name"] == "duplicate_conflicting_bytes")
        self.assertEqual(conflict["sink_result"], "conflict")
        self.assertFalse(conflict["cursor_advance"])

    def test_delivery_ack_boundary_and_duplicate_key(self) -> None:
        by_name = {case["name"]: case for case in self.fixture["delivery_cases"]}
        self.assertTrue(by_name["ack_after_sink"]["cursor_advance"])
        self.assertFalse(by_name["sink_failure_retries"]["cursor_advance"])
        self.assertTrue(by_name["duplicate_same_bytes"]["cursor_advance"])
        self.assertEqual(
            (by_name["duplicate_same_bytes"]["input"]["session_id"], by_name["duplicate_same_bytes"]["input"]["seq"]),
            (by_name["ack_after_sink"]["input"]["session_id"], by_name["ack_after_sink"]["input"]["seq"]),
        )

    def test_event_shape_is_closed(self) -> None:
        event = self.fixture["events"][0]["event"]
        self.assertEqual(
            set(event),
            {"schema_version", "tenant_id", "session_id", "seq", "record_digest", "chain_digest", "record_kind", "turn_id", "operation_id", "attempt", "policy", "identity"},
        )
        altered = copy.deepcopy(event)
        altered["unexpected"] = True
        self.assertNotEqual(set(altered), set(event))
        self.assertEqual(self.schema["$defs"]["Event"]["additionalProperties"], False)
