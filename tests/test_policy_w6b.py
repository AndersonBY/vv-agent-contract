from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import contractctl  # noqa: E402
import policy_w6b  # noqa: E402
import session_validation  # noqa: E402


class PolicyW6bTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = contractctl.load_json(ROOT / "fixtures/policy_w6b.json")
        cls.schema = contractctl.load_json(ROOT / "fixtures/policy_w6b.schema.json")

    def test_fixture_is_closed_and_digest_is_canonical(self) -> None:
        session_validation.validate_schema(self.fixture, self.schema)
        policy_w6b.validate_policy_document(ROOT, self.fixture["policy"])
        self.assertEqual(
            policy_w6b.policy_digest(ROOT, self.fixture["policy"]),
            self.fixture["policy"]["digest"],
        )

    def test_decision_point_records_effect_and_policy(self) -> None:
        policy = self.fixture["policy"]
        for case in self.fixture["decision_cases"]:
            with self.subTest(case=case["name"]):
                self.assertEqual(policy_w6b.evaluate_policy(policy, case["request"]), case["expected"])
                policy_w6b.validate_decision(ROOT, case["expected"], policy["digest"])

    def test_approval_quorum_binds_exact_scope_and_distinct_actors(self) -> None:
        policy = self.fixture["policy"]
        approval = self.fixture["approval_cases"][0]["approval"]
        rule = policy["rules"][1]
        policy_w6b.validate_approval_quorum(ROOT, approval, policy=policy, rule=rule)

        altered = copy.deepcopy(approval)
        altered["scope"]["request_digest"] = "c" * 64
        with self.assertRaisesRegex(session_validation.ValidationError, "scope mismatch"):
            policy_w6b.validate_approval_quorum(ROOT, altered, policy=policy, rule=rule)

        altered = copy.deepcopy(approval)
        altered["approvers"][1]["actor"]["subject_id"] = altered["approvers"][0]["actor"]["subject_id"]
        with self.assertRaisesRegex(session_validation.ValidationError, "duplicate approver"):
            policy_w6b.validate_approval_quorum(ROOT, altered, policy=policy, rule=rule)

        altered = copy.deepcopy(approval)
        altered["approvers"][0]["actor"]["subject_id"] = altered["requester"]["subject_id"]
        with self.assertRaisesRegex(session_validation.ValidationError, "self approval"):
            policy_w6b.validate_approval_quorum(ROOT, altered, policy=policy, rule=rule)

    def test_approval_vote_binds_the_same_policy_scope_and_expiry(self) -> None:
        policy = self.fixture["policy"]
        approval = self.fixture["approval_cases"][0]["approval"]
        rule = policy["rules"][1]
        approver = approval["approvers"][0]
        vote = {
            "operation_id": approval["scope"]["operation_id"],
            "attempt": approval["scope"]["attempt"],
            "request_id": "approval-request-1",
            "request_digest": approval["request_digest"],
            "decision": "allow_session",
            "scope": approval["scope"],
            "policy_digest": approval["policy_digest"],
            "rule_id": approval["rule_id"],
            "expires_ms": approval["expires_ms"],
            "quorum": rule["approvers"]["count"],
            "actor": approver["actor"],
            "approved_ms": approver["approved_ms"],
        }
        policy_w6b.validate_approval_vote(ROOT, vote, policy=policy, rule=rule)
        altered = copy.deepcopy(vote)
        altered["scope"]["rule_id"] = "other-rule"
        with self.assertRaisesRegex(session_validation.ValidationError, "scope rule mismatch"):
            policy_w6b.validate_approval_vote(ROOT, altered, policy=policy, rule=rule)
