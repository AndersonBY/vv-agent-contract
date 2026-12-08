"""Validation and canonical digest helpers for the W6b policy allocation."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Protocol

from contractctl import load_json
from session_validation import jcs_bytes, require, validate_schema

SCHEMA_NAME = "policy_w6b.schema.json"
POLICY_VERSION = "vv-agent.policy.v1"
EFFECTS = {"allow", "deny", "require_approval"}


class PolicyDecisionPoint(Protocol):
    """External engines return the same durable decision shape."""

    def decide(self, request: dict[str, Any], *, policy_digest: str) -> dict[str, Any]: ...


def canonical_policy_bytes(root: Path, policy: dict[str, Any]) -> bytes:
    body = {key: value for key, value in policy.items() if key != "digest"}
    return jcs_bytes(root, body)


def policy_digest(root: Path, policy: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_policy_bytes(root, policy)).hexdigest()


def validate_policy_document(root: Path, policy: dict[str, Any]) -> None:
    schema = load_json(root / "fixtures" / SCHEMA_NAME)
    validate_schema(policy, schema["$defs"]["PolicyDocument"], schema)
    require(policy["digest"] == policy_digest(root, policy), "policy digest mismatch")
    ids: set[str] = set()
    for rule in policy["rules"]:
        require(rule["id"] not in ids, "duplicate policy rule id")
        ids.add(rule["id"])
        if rule["effect"] == "require_approval":
            approvers = rule.get("approvers")
            require(approvers is not None, "approval rule requires approvers")
            require(approvers["count"] >= 1, "approval quorum must be positive")
        else:
            require("approvers" not in rule, "only approval rules may declare approvers")


def validate_decision(root: Path, decision: dict[str, Any], policy_digest_value: str) -> None:
    schema = load_json(root / "fixtures" / SCHEMA_NAME)
    validate_schema(decision, schema["$defs"]["PolicyDecision"], schema)
    require(decision["policy_digest"] == policy_digest_value, "decision policy digest mismatch")


def validate_approval_quorum(root: Path, approval: dict[str, Any], *, policy: dict[str, Any], rule: dict[str, Any]) -> None:
    schema = load_json(root / "fixtures" / SCHEMA_NAME)
    validate_schema(approval, schema["$defs"]["ApprovalRecord"], schema)
    require(approval["policy_digest"] == policy["digest"], "approval policy digest mismatch")
    require(approval["rule_id"] == rule["id"], "approval rule mismatch")
    require(rule["effect"] == "require_approval", "approval rule effect mismatch")
    required = rule["approvers"]
    require(len(approval["approvers"]) >= required["count"], "approval quorum not met")
    subjects = [item["actor"]["subject_id"] for item in approval["approvers"]]
    require(len(subjects) == len(set(subjects)), "duplicate approver")
    attribute = required["attribute"]
    for item in approval["approvers"]:
        actor = item["actor"]
        require(actor["tenant_id"] == approval["requester"]["tenant_id"], "approver tenant mismatch")
        require(actor["attributes"].get(attribute["name"]) == attribute["value"], "approver attribute mismatch")
    if required.get("distinct_from_requester", False):
        require(all(subject != approval["requester"]["subject_id"] for subject in subjects), "self approval")
    require(approval["scope"]["request_digest"] == approval["request_digest"], "approval scope mismatch")
    require(approval["scope"]["policy_digest"] == approval["policy_digest"], "approval scope policy mismatch")
    require(approval["scope"]["rule_id"] == approval["rule_id"], "approval scope rule mismatch")
    require(approval["scope"]["expires_ms"] == approval["expires_ms"], "approval scope expiry mismatch")


def validate_approval_vote(root: Path, vote: dict[str, Any], *, policy: dict[str, Any], rule: dict[str, Any]) -> None:
    schema = load_json(root / "fixtures" / SCHEMA_NAME)
    validate_schema(vote, schema["$defs"]["ApprovalVote"], schema)
    require(rule["effect"] == "require_approval", "approval vote rule effect mismatch")
    require(vote["policy_digest"] == policy["digest"], "approval vote policy digest mismatch")
    require(vote["rule_id"] == rule["id"], "approval vote rule mismatch")
    require(vote["request_digest"] == vote["scope"]["request_digest"], "approval vote request mismatch")
    require(vote["policy_digest"] == vote["scope"]["policy_digest"], "approval vote scope policy mismatch")
    require(vote["rule_id"] == vote["scope"]["rule_id"], "approval vote scope rule mismatch")
    require(vote["expires_ms"] == vote["scope"]["expires_ms"], "approval vote scope expiry mismatch")


def _matches(rule: dict[str, Any], request: dict[str, Any]) -> bool:
    for key, expected in rule["match"].items():
        actual = request.get(key)
        if isinstance(expected, list):
            if actual not in expected:
                return False
        elif key == "classification_at_least":
            levels = ["public", "internal", "confidential", "restricted"]
            if actual not in levels or levels.index(actual) < levels.index(expected):
                return False
        elif actual != expected:
            return False
    return True


def evaluate_policy(policy: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    """Evaluate rules in document order, retaining the first matching rule."""
    for rule in policy["rules"]:
        if _matches(rule, request):
            return {"policy_digest": policy["digest"], "rule_id": rule["id"], "effect": rule["effect"]}
    return {"policy_digest": policy["digest"], "rule_id": "default", "effect": policy["default"]}
