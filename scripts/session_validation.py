"""Strict current session fixture checks, independent of runtime implementation."""

from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import math
import re
import struct
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from capture_gateway_w5 import CAPTURE as W5_CAPTURE, validate_capture as validate_w5_capture
from contractctl import load_json, strict_json_loads

DRAFT = "https://json-schema.org/draft/2020-12/schema"
RECORD_KINDS = {
    "session_created",
    "turn_started",
    "input_applied",
    "op_planned",
    "op_prepared",
    "turn_parked",
    "op_started",
    "op_parked",
    "op_completed",
    "op_unknown",
    "context_compacted",
    "boundary_recorded",
    "usage_observed",
    "turn_ended",
}
INBOX_KINDS = {
    "user",
    "steer",
    "follow_up",
    "provider_result",
    "approval_answer",
    "approval_vote",
    "child_result",
    "control",
    "provider_evidence",
    "model_selection",
}
BOUNDARY_STAGES = {
    "before_memory",
    "after_cycle",
    "memory_started",
    "memory_completed",
    "session_memory_saved",
    "output_checked",
    "budget",
}
HANDLE_VARIANTS = {"provider", "approval", "user", "child"}
HISTORICAL_SESSION_FIXTURES = {
    "host_summary_requests.json",
    "model_rejection.json",
    "session_projection.json",
    "unseen_input_protection.json",
    "yieldable_waits.json",
}
S1_CONTENT_CAPTURE = "session_content_capture_s1.json"
S1_PROJECTION_CAPTURE = "session_projection_s1.json"
# The current producer corpus uses the default SQLite tenant. Curated records
# need not retain a creation row, so the tenant comes from that fixture context.
S1_CAPTURE_TENANT = "default"
KEYWORDS = {
    "$schema",
    "$defs",
    "$ref",
    "type",
    "const",
    "enum",
    "oneOf",
    "anyOf",
    "allOf",
    "if",
    "then",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "minItems",
    "maxItems",
    "uniqueItems",
    "minLength",
    "maxLength",
    "pattern",
    "minimum",
    "maximum",
    "exclusiveMinimum",
}


class ValidationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def json_value(value: Any) -> None:
    """Enforce I-JSON even inside explicitly opaque content maps."""
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        require(abs(value) <= 9007199254740991, "unsafe integer")
    elif type(value) is float:
        require(math.isfinite(value), "nonfinite number")
    elif isinstance(value, str):
        require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "lone surrogate")
    elif isinstance(value, list):
        for item in value:
            json_value(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            require(isinstance(key, str), "non-string object key")
            json_value(key)
            json_value(item)
    else:
        raise ValidationError("non-JSON host object")


def check_schema_keywords(schema: dict[str, Any]) -> None:
    require(
        not set(schema) - KEYWORDS,
        f"unsupported schema keywords: {set(schema) - KEYWORDS}",
    )
    for key in ("oneOf", "anyOf", "allOf"):
        for child in schema.get(key, []):
            check_schema_keywords(child)
    for key in ("if", "then", "items"):
        if key in schema:
            check_schema_keywords(schema[key])
    for child in schema.get("properties", {}).values():
        check_schema_keywords(child)
    for child in schema.get("$defs", {}).values():
        check_schema_keywords(child)


def matches(value: Any, schema: dict[str, Any], root: dict[str, Any]) -> bool:
    try:
        validate_schema(value, schema, root)
    except ValidationError:
        return False
    return True


def validate_schema(
    value: Any, schema: dict[str, Any], root: dict[str, Any] | None = None
) -> None:
    """Draft 2020-12 keywords emitted here, with codec-strict integer types."""
    if root is None:
        root = schema
    if "$ref" in schema:
        reference = schema["$ref"]
        prefix = "#/$defs/"
        require(reference.startswith(prefix), "unsupported schema reference")
        name = reference[len(prefix) :]
        require(name in root.get("$defs", {}), f"missing schema definition: {name}")
        validate_schema(value, root["$defs"][name], root)
        return
    if "minItems" in schema:
        require(isinstance(value, list) and len(value) >= schema["minItems"], "too few items")
    if "maxItems" in schema:
        require(isinstance(value, list) and len(value) <= schema["maxItems"], "too many items")
    if "type" in schema:
        types = {
            "null": value is None,
            "boolean": type(value) is bool,
            "integer": type(value) is int,
            "number": type(value) in (int, float),
            "string": isinstance(value, str),
            "array": isinstance(value, list),
            "object": isinstance(value, dict),
        }
        require(types[schema["type"]], f"expected {schema['type']}")
    if "const" in schema:
        require(value == schema["const"], "const mismatch")
    if "enum" in schema:
        require(value in schema["enum"], "enum mismatch")
    for key in ("oneOf", "anyOf"):
        if key in schema:
            count = sum(matches(value, branch, root) for branch in schema[key])
            require(count == 1 if key == "oneOf" else count > 0, f"{key} mismatch")
    for child in schema.get("allOf", []):
        validate_schema(value, child, root)
    if "if" in schema and matches(value, schema["if"], root) and "then" in schema:
        validate_schema(value, schema["then"], root)
    if isinstance(value, dict):
        require(
            set(schema.get("required", [])) <= set(value), "missing required fields"
        )
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            require(set(value) <= set(properties), "unknown fields")
        if isinstance(schema.get("additionalProperties"), dict):
            for key in value.keys() - properties.keys():
                validate_schema(value[key], schema["additionalProperties"], root)
        for key in value.keys() & properties.keys():
            validate_schema(value[key], properties[key], root)
    if isinstance(value, list):
        if schema.get("uniqueItems") is True:
            encoded = [json_key(item) for item in value]
            require(len(encoded) == len(set(encoded)), "duplicate array item")
        if "items" in schema:
            for item in value:
                validate_schema(item, schema["items"], root)
    if isinstance(value, str):
        require(len(value) >= schema.get("minLength", 0), "short string")
        require(len(value) <= schema.get("maxLength", math.inf), "long string")
        if "pattern" in schema:
            require(re.search(schema["pattern"], value) is not None, "pattern mismatch")
    if type(value) in (int, float):
        require(value > schema.get("exclusiveMinimum", -math.inf), "exclusive minimum")
        require(
            schema.get("minimum", -math.inf)
            <= value
            <= schema.get("maximum", math.inf),
            "number bounds",
        )


def require_sorted_unique(value: list[str], label: str) -> None:
    require(len(value) == len(set(value)), f"{label} contains duplicate items")
    require(value == sorted(value), f"{label} is not sorted")


def validate_content_ref(value: dict[str, Any], label: str) -> None:
    source = value["labels"]["source"]
    source_order = {"system": 0, "user": 1, "internal": 2, "untrusted": 3}
    require(len(source) == len(set(source)), f"{label}.labels.source contains duplicate items")
    require(
        [source_order[item] for item in source] == sorted(source_order[item] for item in source),
        f"{label}.labels.source is not in source-kind order",
    )


def validate_content_refs(value: Any, label: str = "wire") -> None:
    for node in walk(value):
        if isinstance(node, dict) and set(node) == {
            "content_id",
            "mac",
            "size",
            "key_id",
            "labels",
        }:
            validate_content_ref(node, label)


def content_ref_entries(
    value: Any, path: tuple[str | int, ...] = ()
) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if set(value) == {"content_id", "mac", "size", "key_id", "labels"}:
            return [{"path": list(path), **value}]
        for key, child in value.items():
            refs.extend(content_ref_entries(child, (*path, key)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            refs.extend(content_ref_entries(child, (*path, index)))
    return sorted(
        refs,
        key=lambda ref: json.dumps(
            ref["path"], ensure_ascii=True, separators=(",", ":")
        ),
    )


def validate_proof_signature(value: str, label: str) -> None:
    try:
        raw = base64.b64decode(value, validate=True)
    except ValueError as exc:
        raise ValidationError(f"{label} is not canonical base64") from exc
    require(bool(raw), f"{label} is empty")
    require(base64.b64encode(raw).decode("ascii") == value, f"{label} is not canonical base64")


def record_id(wire: dict[str, Any]) -> str:
    kind, p = wire["kind"], wire["payload"]
    if kind == "session_created":
        return f"session/{wire['session_id']}/created"
    if kind in {"turn_started", "turn_ended"}:
        return f"turn/{wire['turn_id']}/{kind[5:]}"
    if kind == "turn_parked":
        return f"turn/{wire['turn_id']}/wait/{p['interaction_id']}"
    if kind == "input_applied":
        return f"input/{p['input']['input_id']}/applied"
    if kind.startswith("op_"):
        suffix = "result" if kind == "op_completed" else kind[3:]
        if kind == "op_parked":
            suffix += "/" + p["phase"]
        return f"op/{wire['operation_id']}/{wire['attempt']}/{suffix}"
    if kind == "boundary_recorded":
        return f"turn/{wire['turn_id']}/boundary/{p['stage']}/{p['boundary_id']}"
    if kind == "context_compacted":
        suffix = (
            "" if p["summary_operation_id"] is None else "/" + p["summary_operation_id"]
        )
        return f"compact/{p['source_digest']}/{p['mode']}{suffix}"
    return f"usage/{p['meter_id']}/{p['observation']}"


def walk(value: Any):
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def json_key(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest_inputs(value: Any):
    for node in walk(value):
        if isinstance(node, dict):
            for field in ("request", "result", "definition", "input"):
                if field in node:
                    try:
                        json_value(node[field])
                    except ValidationError:
                        continue
                    yield node[field]


EXECUTION_ID_DOMAIN = "vv-agent/S1/execution-identity"
COMMAND_DIGEST_DOMAIN = "vv-agent/S1/command-digest"
ENVIRONMENT_CAPABILITY_FIELDS = (
    "environment_id",
    "generation",
    "isolation",
    "network",
    "enforces_network_policy",
    "enforces_resource_limits",
    "persistent",
    "environment_capabilities",
    "network_policy_ref_digest",
    "isolation_policy_ref_digest",
)


def jcs_bytes(root: Path, value: Any) -> bytes:
    return jcs_batch(root, [value])[0]


def jcs_batch(root: Path, values: list[Any]) -> list[bytes]:
    result = subprocess.run(
        ["node", str(root / "scripts/verify_jcs.mjs"), "--canonicalize"],
        input=json.dumps(values, ensure_ascii=True, allow_nan=False),
        text=True,
        capture_output=True,
        check=False,
    )
    require(result.returncode == 0, f"canonical encoding failed: {result.stderr[:500]}")
    encoded = json.loads(result.stdout)
    require(len(encoded) == len(values), "canonical encoding count")
    return [base64.b64decode(item, validate=True) for item in encoded]


def trust_case_decision(case: dict[str, Any], classifications: list[str]) -> tuple[int, str]:
    context = case["context"]
    classification = classifications.index(context["classification"])
    if case["kind"] == "model":
        ceiling, region, allowed = case["max_classification"], case["region"], case["allowed_regions"]
        if ceiling is None or region is None or classification > classifications.index(ceiling):
            return 6, "deny"
        if allowed is not None and region not in allowed:
            return 6, "deny"
        return 7, "allow"

    side_effect, network = case["side_effect"], case["environment_network"]
    tainted = "untrusted" in context["source"]
    if side_effect is None:
        return 1, "deny"
    if side_effect == "unknown":
        return 2, "deny"
    if network == "open" and classification >= classifications.index("confidential"):
        return 3, "deny"
    if (tainted and side_effect in {"network", "external"}) or (
        side_effect == "execute" and (network is None or tainted and network != "none")
    ):
        return 4, "require_approval"
    if side_effect in {"external", "network", "execute"} and not case["host_allow"]:
        return 5, "require_approval"
    return 7, "allow"


def validate_content_trust(root: Path, fixture: dict[str, Any]) -> int:
    schema = load_json(root / "fixtures/content_trust.schema.json")
    check_schema_keywords(schema)
    validate_schema(fixture, schema)
    properties = schema["$defs"]["ContentLabels"]["properties"]
    sources = properties["source"]["items"]["enum"]
    classifications = properties["classification"]["enum"]
    for value in walk(fixture):
        if isinstance(value, dict) and value.keys() == {"source", "classification"}:
            require(value["source"] == sorted(value["source"], key=sources.index), "trust label order")

    for vector in fixture["label_vectors"]:
        labels = vector["values"]
        require(bool(labels), f"empty trust join: {vector['name']}")
        source_set = {source for label in labels for source in label["source"]}
        expected = {
            "source": [source for source in sources if source in source_set],
            "classification": max((label["classification"] for label in labels), key=classifications.index),
        }
        require(vector["joined"] == expected, f"incorrect trust join: {vector['name']}")
    legacy = fixture["legacy_labels"]
    require(
        legacy["stored"]["source"] == [] and legacy["effective"] == {**legacy["stored"], "source": ["untrusted"]},
        "strict observation of legacy labels must preserve classification and add untrusted",
    )

    baseline, prompt = fixture["baseline"], fixture["prompt"]
    preimage = {field: baseline[field] for field in ("rules", "version")}
    baseline_bytes, prompt_bytes = jcs_batch(root, [preimage, prompt["text"]])
    expected_rules = [f"W6A-{number:02d}" for number in range(1, 8)]
    require(
        baseline["rules"] == expected_rules and baseline["digest"] == hashlib.sha256(baseline_bytes).hexdigest(),
        "W6a baseline rule order or digest mismatch",
    )
    quoted = prompt_bytes.decode().replace("<", "\\u003c")
    require(prompt["rendered"] == f"<untrusted-content>\n{quoted}\n</untrusted-content>", "untrusted prompt rendering")
    cases = fixture["decision_cases"]
    require(len(cases) == len({case["name"] for case in cases}), "duplicate baseline decision case")
    for case in cases:
        number, effect = trust_case_decision(case, classifications)
        expected_decision = {"rule_id": expected_rules[number - 1], "effect": effect}
        if number == 1:
            expected_decision["error_code"] = "tool_metadata_required"
        elif number in {2, 3}:
            expected_decision["error_code"] = "tool_baseline_policy_denied"
        require(
            case["expected"] == expected_decision,
            f"incorrect baseline decision: {case['name']}",
        )
    require({case["expected"]["rule_id"] for case in cases} == set(expected_rules), "baseline rule coverage")
    approval = fixture["approval"]
    binding = approval["binding"]
    require(
        binding["policy_digest"] == baseline["digest"]
        and binding["rule_id"] == "W6A-04"
        and approval["received_ms"] < binding["expires_ms"]
        and approval["approving_principal"]["tenant_id"] == binding["tenant_id"],
        "example approval does not bind an unexpired mandatory rule and authorized tenant",
    )
    return len(cases)


def execution_identity_digest(root: Path, value: dict[str, Any]) -> str:
    fact = {
        "domain": EXECUTION_ID_DOMAIN,
        "framing_version": 1,
        "operation_key": value["operation_key"],
        "tenant_id": value["tenant_id"],
        "environment_id": value["environment_id"],
    }
    return hashlib.sha256(jcs_bytes(root, fact)).hexdigest()


def environment_capabilities_digest(root: Path, value: dict[str, Any]) -> str:
    fact = {field: value[field] for field in ENVIRONMENT_CAPABILITY_FIELDS}
    require_sorted_unique(
        fact["environment_capabilities"], "environment.environment_capabilities"
    )
    return hashlib.sha256(jcs_bytes(root, fact)).hexdigest()


def validate_execution_identity(root: Path, value: dict[str, Any]) -> None:
    require(
        value["operation_key"]
        == f"{value['session_id']}/{value['operation_id']}",
        "execution operation key mismatch",
    )
    require(
        value["execution_id"] == execution_identity_digest(root, value),
        "execution identity digest mismatch",
    )


def validate_provider_outcome_binding(
    binding: dict[str, Any], outcome: dict[str, Any] | None
) -> None:
    if outcome is None:
        return
    if outcome["kind"] != "Accepted":
        return
    require(
        set(outcome) == {"kind", "handle", "yield_on_steer"},
        "Accepted outcome shape mismatch",
    )
    require(type(outcome["yield_on_steer"]) is bool, "Accepted yield_on_steer must be boolean")
    handle = outcome["handle"]
    for field in (
        "operation_id",
        "attempt",
        "request_digest",
        "execution_id",
        "command_digest",
        "environment_id",
        "generation",
    ):
        require(handle[field] == binding[field], f"provider handle {field} mismatch")
    require(handle["provider"] == binding["provider_id"], "provider handle provider mismatch")
    require(bool(handle["evidence"]), "provider handle evidence missing")


def validate_provider_lookup_result(root: Path, value: dict[str, Any]) -> None:
    binding = value["binding"]
    require(
        binding["idempotency_key"]
        == f"{binding['session_id']}/{binding['operation_id']}",
        "lookup idempotency key mismatch",
    )
    validate_execution_identity(
        root,
        {
            "operation_key": binding["idempotency_key"],
            "tenant_id": binding["tenant_id"],
            "environment_id": binding["environment_id"],
            "session_id": binding["session_id"],
            "operation_id": binding["operation_id"],
            "execution_id": binding["execution_id"],
        },
    )
    status = value["status"]
    outcome = value["outcome"]
    expected_kind = {
        "not_started": None,
        "running": "Accepted",
        "exited": "Definitive",
        "unknown": "Unknown",
    }[status]
    require(
        (outcome["kind"] if outcome is not None else None) == expected_kind,
        "lookup status/outcome mismatch",
    )
    require(bool(value["evidence"]), "lookup evidence missing")
    validate_provider_outcome_binding(binding, outcome)
    if outcome is not None and outcome["kind"] == "Definitive":
        contract = load_json(root / "fixtures/bounded_tool_result.json")["result_contract"]
        result = outcome["result"]
        require(
            set(contract["required_fields"]) <= set(result),
            "definitive tool result missing required fields",
        )
        require(
            result["status_code"] in ("SUCCESS", "ERROR"),
            "definitive tool result status must be terminal",
        )
        require(bool(outcome["evidence"]), "definitive evidence missing")
    if outcome is not None and outcome["kind"] == "Unknown":
        require(bool(outcome["reason"]), "unknown reason missing")


def apply_patch_operations(value: Any, operations: list[dict[str, Any]]) -> None:
    for operation in operations:
        target = value
        for part in operation["path"][:-1]:
            target = target[part]
        field = operation["path"][-1]
        if operation.get("delete"):
            del target[field]
        else:
            target[field] = copy.deepcopy(operation["set"])


def lookup_rejection_code(
    root: Path,
    expected_binding: dict[str, Any],
    expected_environment: dict[str, Any],
    expected_operational_policy: dict[str, Any],
    result: dict[str, Any],
    actual_environment: dict[str, Any],
    actual_operational_policy: dict[str, Any],
    *,
    authenticated: bool,
    transport_available: bool,
) -> str | None:
    if not transport_available:
        return "unknown_transport"
    if not authenticated:
        return "authorization_mismatch"

    binding = result["binding"]
    for field in (
        "tenant_id",
        "session_id",
        "operation_id",
        "attempt",
        "request_digest",
        "idempotency_key",
        "execution_id",
        "environment_id",
        "generation",
        "provider_id",
    ):
        if binding[field] != expected_binding[field]:
            return "binding_mismatch"
    if binding["command_digest"] != expected_binding["command_digest"]:
        return "command_mismatch"

    if actual_environment["environment_id"] != expected_environment["environment_id"]:
        return "environment_mismatch"
    if actual_environment["generation"] != expected_environment["generation"]:
        return "generation_mismatch"
    isolation_rank = {"none": 0, "container": 1, "microvm": 2}
    if isolation_rank[actual_environment["isolation"]] < isolation_rank[
        expected_environment["isolation"]
    ]:
        return "isolation_downgrade"
    if actual_environment["isolation"] != expected_environment["isolation"]:
        return "environment_mismatch"
    network_rank = {"none": 0, "allowlist": 1, "open": 2}
    if network_rank[actual_environment["network"]] > network_rank[
        expected_environment["network"]
    ]:
        return "network_policy_widening"
    if actual_environment["network"] != expected_environment["network"]:
        return "environment_mismatch"
    for field in ("enforces_network_policy", "enforces_resource_limits", "persistent"):
        if actual_environment[field] != expected_environment[field]:
            return "enforcement_downgrade"
    for field in (
        "environment_capabilities",
        "network_policy_ref_digest",
        "isolation_policy_ref_digest",
    ):
        if actual_environment[field] != expected_environment[field]:
            return "policy_digest_mismatch"
    actual_digest = actual_environment["capabilities_digest"]
    expected_digest = expected_environment["capabilities_digest"]
    if actual_digest != expected_digest or (
        actual_digest is not None
        and actual_digest
        != environment_capabilities_digest(root, actual_environment)
    ):
        return "capability_digest_mismatch"
    if actual_operational_policy != expected_operational_policy:
        return "policy_digest_mismatch"
    return None


def validate_execution_worker_w3(root: Path) -> dict[str, int]:
    fixture = load_json(root / "fixtures/execution_worker_w3.json")
    schema = load_json(root / "fixtures/execution_worker_w3.schema.json")
    try:
        validate_schema(fixture, schema, schema)
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(f"execution worker schema: {exc}") from exc
    require(fixture["contract_version"] == "41.0.0", "W3 contract version")
    require(fixture["feature_level"] == 3, "W3 feature level")
    require(fixture["status"] == "contract-allocation-only", "W3 provenance status")
    require(
        fixture["provenance"]["producer_capture"] is False
        and fixture["provenance"]["adoption_evidence"] is False,
        "W3 producer adoption claim",
    )
    require(
        fixture["provider_outcomes"]
        == {
            "not_started": None,
            "running": "Accepted",
            "exited": "Definitive",
            "unknown": "Unknown",
        },
        "provider outcome allocation",
    )

    environment = fixture["environment"]
    if environment["capabilities_digest"] is not None:
        require(
            environment["capabilities_digest"]
            == environment_capabilities_digest(root, environment),
            "W3 environment capabilities digest",
        )

    for vector in fixture["identity_vectors"]:
        identity = vector["identity"]
        fact = {
            "domain": fixture["framing"]["execution_id"]["domain"],
            "framing_version": fixture["framing"]["execution_id"]["framing_version"],
            "operation_key": identity["operation_key"],
            "tenant_id": identity["tenant_id"],
            "environment_id": identity["environment_id"],
        }
        canonical = jcs_bytes(root, fact)
        preimage = canonical
        require(
            base64.b64decode(vector["canonical_json_base64"], validate=True)
            == canonical,
            f"W3 identity canonical bytes: {vector['name']}",
        )
        require(
            vector["canonical_json_utf8_bytes"] == len(canonical),
            f"W3 identity byte count: {vector['name']}",
        )
        require(
            base64.b64decode(vector["preimage_base64"], validate=True) == preimage,
            f"W3 identity preimage: {vector['name']}",
        )
        expected = hashlib.sha256(preimage).hexdigest()
        require(expected == vector["execution_id"], f"W3 identity digest: {vector['name']}")
        require(expected == identity["execution_id"], f"W3 identity value: {vector['name']}")
        excluded = set(fixture["framing"]["execution_id"]["excluded_fields"])
        for variant in vector["excluded_context_variants"]:
            require(set(variant) == excluded, f"W3 excluded identity fields: {vector['name']}")
            variant_fact = {**fact, **variant}
            require(
                execution_identity_digest(root, variant_fact)
                == expected,
                f"W3 identity changed by excluded context: {vector['name']}",
            )

    for vector in fixture["command_digest_vectors"]:
        environment_digest = vector["environment"]["capabilities_digest"]
        if environment_digest is not None:
            require(
                environment_digest
                == environment_capabilities_digest(root, vector["environment"]),
                f"W3 command environment digest: {vector['name']}",
            )
        fact = {
            "domain": fixture["framing"]["command_digest"]["domain"],
            "framing_version": fixture["framing"]["command_digest"]["framing_version"],
            "purpose": fixture["framing"]["command_digest"]["purpose"],
            "tenant_id": vector["tenant_id"],
            "session_id": vector["session_id"],
            "command_spec": vector["command_spec"],
            "environment": vector["environment"],
            "operational_policy": vector["operational_policy"],
        }
        canonical = jcs_bytes(root, fact)
        preimage = canonical
        require(
            base64.b64decode(vector["canonical_json_base64"], validate=True)
            == canonical,
            f"W3 command canonical bytes: {vector['name']}",
        )
        require(
            vector["canonical_json_utf8_bytes"] == len(canonical),
            f"W3 command byte count: {vector['name']}",
        )
        require(
            base64.b64decode(vector["preimage_base64"], validate=True) == preimage,
            f"W3 command preimage: {vector['name']}",
        )
        digest = hmac.new(
            base64.b64decode(vector["session_data_key_base64"], validate=True),
            preimage,
            hashlib.sha256,
        ).hexdigest()
        require(digest == vector["command_digest"], f"W3 command digest: {vector['name']}")

    preparation = fixture["preparation_binding"]
    base_command = fixture["command_digest_vectors"][0]
    prepared_fact = {
        "domain": fixture["framing"]["command_digest"]["domain"],
        "framing_version": fixture["framing"]["command_digest"]["framing_version"],
        "purpose": fixture["framing"]["command_digest"]["purpose"],
        "tenant_id": base_command["tenant_id"],
        "session_id": base_command["session_id"],
        "command_spec": preparation["hook_patched_command_spec"],
        "environment": base_command["environment"],
        "operational_policy": base_command["operational_policy"],
    }
    prepared_canonical = jcs_bytes(root, prepared_fact)
    prepared_digest = hmac.new(
        base64.b64decode(base_command["session_data_key_base64"], validate=True),
        prepared_canonical,
        hashlib.sha256,
    ).hexdigest()
    require(
        prepared_digest == preparation["prepared_command_digest"],
        "W3 prepared command digest",
    )
    require(
        preparation["proposal_command_digest"] == base_command["command_digest"]
        and preparation["prepared_command_digest"] != preparation["proposal_command_digest"],
        "W3 hook-patched command must replace the proposal digest",
    )
    require(
        preparation["retry_source"]
        == "first_op_prepared_request_digest_command_digest"
        and preparation["retry_runs_before_tool_hooks"] is False,
        "W3 retry command binding",
    )

    expected_binding = fixture["lookup_binding"]
    ids = {
        "operation_key": expected_binding["idempotency_key"],
        "tenant_id": expected_binding["tenant_id"],
        "environment_id": expected_binding["environment_id"],
        "session_id": expected_binding["session_id"],
        "operation_id": expected_binding["operation_id"],
        "execution_id": expected_binding["execution_id"],
    }
    require(
        expected_binding["execution_id"] == execution_identity_digest(root, ids),
        "W3 lookup execution identity",
    )
    require(
        expected_binding["idempotency_key"]
        == f"{expected_binding['session_id']}/{expected_binding['operation_id']}",
        "W3 lookup idempotency key",
    )
    require(
        expected_binding["command_digest"]
        == fixture["command_digest_vectors"][0]["command_digest"],
        "W3 lookup command digest",
    )

    lookup_results = {item["name"]: item for item in fixture["lookup_results"]}
    require(
        set(lookup_results)
        == {
            "not_started_proves_absence_and_allows_one_retry",
            "running_reuses_original_execution",
            "exited_reconciles_original_terminal_result",
            "unknown_transport_or_registry_preserves_unknown",
        },
        "W3 lookup status coverage",
    )
    expected_disposition = {
        "not_started": "no_effects_and_retry_once",
        "running": "reuse_running_execution",
        "exited": "reconcile_terminal_execution",
        "unknown": "preserve_unknown",
    }
    for item in fixture["lookup_results"]:
        result = item["result"]
        validate_provider_lookup_result(root, result)
        require(result["binding"] == expected_binding, f"W3 lookup binding: {item['name']}")
        require(
            item["expected_disposition"]
            == expected_disposition[result["status"]],
            f"W3 lookup disposition: {item['name']}",
        )
        if result["status"] == "unknown":
            require(
                item["transport_available"] is False
                and item["authenticated"] is False
                and item["retry_allowed"] is False,
                "unknown transport must preserve uncertain state",
            )
        else:
            require(
                item["transport_available"] is True
                and item["authenticated"] is True,
                f"W3 authenticated lookup evidence: {item['name']}",
            )
        require(
            item["retry_allowed"] == (result["status"] == "not_started"),
            f"W3 retry permission: {item['name']}",
        )

    storage = fixture["lookup_storage_boundary"]
    retained = storage["retained_evidence"]
    require(
        storage["logical_source"] == "lookup_results[].result",
        "W3 logical lookup source",
    )
    validate_schema(
        retained,
        load_json(root / "fixtures/session_inbox.schema.json"),
        load_json(root / "fixtures/session_inbox.schema.json"),
    )
    validate_content_refs(retained)
    provider_lookup = retained["payload"]["provider_lookup"]
    validate_content_ref(provider_lookup, "provider_evidence.provider_lookup")
    logical_result = storage["content"]["logical_result"]
    validate_provider_lookup_result(root, logical_result)
    require(
        logical_result == lookup_results["running_reuses_original_execution"]["result"],
        "W3 retained lookup content",
    )
    require(
        hashlib.sha256(jcs_bytes(root, logical_result)).hexdigest()
        == storage["content"]["canonical_json_sha256"],
        "W3 retained lookup content digest",
    )
    outer = retained["payload"]
    binding = logical_result["binding"]
    require(
        all(
            outer[key] == binding[key]
            for key in ("operation_id", "attempt", "request_digest")
        ),
        "W3 retained lookup outer binding",
    )
    require(
        storage["content_owner"]
        == {
            "kind": "inbox",
            "input_id": retained["input_id"],
            "tenant_id": retained["actor"]["tenant_id"],
            "session_id": binding["session_id"],
        }
        and storage["content_slot"] == "provider_lookup",
        "W3 retained lookup owner or slot",
    )
    require(
        storage["read_order"]
        == [
            "content_owner",
            "content_slot",
            "decrypt_and_verify_typed_content",
            "provider_lookup_result",
            "outer_binding_and_plan",
        ],
        "W3 retained lookup read order",
    )
    require(
        storage["retry_guard"]["not_started_evidence_persisted_before_retry"] is True
        and storage["retry_guard"]["external_callback_required"] is False,
        "W3 lookup recovery durability",
    )
    require(
        {case["name"] for case in storage["retry_guard"]["invalid_cases"]}
        == {
            "plaintext_lookup_never_enters_storage",
            "foreign_owner_rejected_before_use",
            "wrong_slot_rejected_before_use",
            "logical_binding_mismatch_rejected_before_effect",
            "unpersisted_not_started_never_retries",
        },
        "W3 retained lookup rejection coverage",
    )

    for case in fixture["invalid_lookup_cases"]:
        lookup = copy.deepcopy(lookup_results[case["base_lookup"]]["result"])
        actual_environment = copy.deepcopy(environment)
        actual_policy = copy.deepcopy(fixture["operational_policy"])
        target = {
            "lookup": lookup,
            "environment": actual_environment,
            "operational_policy": actual_policy,
        }[case["patch_target"]]
        apply_patch_operations(target, case["patch"])
        try:
            validate_schema(
                lookup, schema["$defs"]["ProviderLookupResult"], schema
            )
            code = lookup_rejection_code(
                root,
                expected_binding,
                environment,
                fixture["operational_policy"],
                lookup,
                actual_environment,
                actual_policy,
                authenticated=case["authenticated"],
                transport_available=case["transport_available"],
            )
            if code is None:
                validate_provider_lookup_result(root, lookup)
        except (ValidationError, ValueError, KeyError, IndexError, TypeError):
            code = "provider_result_invalid"
        require(code == case["expected_code"], f"W3 invalid case: {case['name']}")

    recovery_cases = {case["name"]: case for case in fixture["recovery_cases"]}
    require(
        set(recovery_cases)
        == {
            "authenticated_not_started_allows_one_new_attempt",
            "after_second_submission_not_started_is_query_only",
            "running_never_starts_again",
            "exited_never_starts_again",
            "unknown_never_starts_again",
        },
        "W3 recovery case coverage",
    )
    for case in fixture["recovery_cases"]:
        retry = case["lookup_status"] == "not_started" and case["submitted_attempts"] == 1
        require(
            case["expected_disposition"]
            == ("start_new_attempt" if retry else "query_or_evidence"),
            f"W3 recovery disposition: {case['name']}",
        )
        require(
            case["expected_next_attempt"] == (2 if retry else None),
            f"W3 recovery attempt bound: {case['name']}",
        )
        require(
            case["reuse_idempotency_key"] and case["reuse_execution_id"],
            f"W3 recovery binding reuse: {case['name']}",
        )

    return {
        "w3_identity_vectors": len(fixture["identity_vectors"]),
        "w3_command_digest_vectors": len(fixture["command_digest_vectors"]),
        "w3_lookup_results": len(fixture["lookup_results"]),
        "w3_invalid_cases": len(fixture["invalid_lookup_cases"]),
        "w3_recovery_cases": len(fixture["recovery_cases"]),
    }


class Codec:
    def __init__(self, root: Path, documents: Any):
        self.root = root
        self.record_schema = load_json(root / "fixtures/session_record.schema.json")
        self.inbox_schema = load_json(root / "fixtures/session_inbox.schema.json")
        for schema, kinds in (
            (self.record_schema, RECORD_KINDS),
            (self.inbox_schema, INBOX_KINDS),
        ):
            require(schema.get("$schema") == DRAFT, "schema draft mismatch")
            check_schema_keywords(schema)
            require(
                {
                    branch["allOf"][1]["properties"]["kind"]["const"]
                    for branch in schema["oneOf"]
                }
                == kinds,
                "schema kind coverage",
            )
        inputs = {json_key(v): v for v in digest_inputs(documents)}
        result = subprocess.run(
            ["node", str(root / "scripts/verify_jcs.mjs"), "--canonicalize"],
            input=json.dumps(list(inputs.values()), ensure_ascii=True, allow_nan=False),
            text=True,
            capture_output=True,
            check=False,
        )
        require(
            result.returncode == 0, f"canonical encoding failed: {result.stderr[:500]}"
        )
        canonical = json.loads(result.stdout)
        require(len(canonical) == len(inputs), "canonical encoding count mismatch")
        self.digests = {
            key: hashlib.sha256(base64.b64decode(raw, validate=True)).hexdigest()
            for key, raw in zip(inputs, canonical)
        }

    def digest(self, value: Any) -> str:
        return self.digests[json_key(value)]

    def validate(self, wire: Any, *, inbox: bool = False) -> None:
        json_value(wire)
        schema = self.inbox_schema if inbox else self.record_schema
        validate_schema(wire, schema, schema)
        require("chain_digest" not in wire, "chain_digest belongs to storage envelope")
        validate_content_refs(wire)
        if inbox:
            if wire["feature_level"] == 3:
                require(
                    wire["kind"] == "provider_evidence",
                    "level 3 inbox kind mismatch",
                )
                validate_content_ref(
                    wire["payload"]["provider_lookup"],
                    "provider_evidence.provider_lookup",
                )
            validate_content_ref(wire["actor"]["attributes"], "inbox.actor.attributes")
            proof = wire["admission_proof"]
            if proof is not None:
                validate_proof_signature(
                    proof["admission_signature"], "inbox.admission_signature"
                )
            if wire["kind"] == "model_selection":
                require(
                    wire["target_turn_id"] is None and wire["generation"] is None,
                    "model selection scope",
                )
            return
        kind, p = wire["kind"], wire["payload"]
        if wire["feature_level"] == 3:
            require(
                kind in {"turn_started", "op_planned", "op_prepared"},
                "level 3 record kind mismatch",
            )
        require(wire["record_id"] == record_id(wire), "wrong record identity")
        operation = kind.startswith("op_")
        require(
            (wire["operation_id"] is not None) == operation,
            "operation identity nullability",
        )
        require((wire["attempt"] is not None) == operation, "attempt nullability")
        if kind == "session_created":
            require(wire["turn_id"] is None, "creation turn must be null")
            validate_content_ref(p["principal"]["attributes"], "principal.attributes")
        elif kind not in {"input_applied", "usage_observed"}:
            require(wire["turn_id"] is not None, "turn required")
        if kind == "op_planned":
            require(
                (p["purpose"] is not None) == (p["op_kind"] == "model"),
                "purpose nullability",
            )
        if kind == "turn_started":
            requirements = p["requirements"]
            require_sorted_unique(
                requirements["capabilities"], "turn_started.requirements.capabilities"
            )
            environment = p["environment"]
            if environment is not None:
                validate_content_ref(environment["descriptor"], "turn_started.environment.descriptor")
                if environment["operational_policy"] is not None:
                    validate_content_ref(
                        environment["operational_policy"],
                        "turn_started.environment.operational_policy",
                    )
                require_sorted_unique(
                    environment["environment_capabilities"],
                    "turn_started.environment.environment_capabilities",
                )
                if wire["feature_level"] == 3:
                    if environment["capabilities_digest"] is not None:
                        require(
                            environment["capabilities_digest"]
                            == environment_capabilities_digest(self.root, environment),
                            "environment capabilities digest mismatch",
                        )
        if kind == "op_planned" and wire["feature_level"] == 3:
            require(p["op_kind"] == "tool", "level 3 plan must be a tool operation")
            identity = p["execution_identity"]
            require(
                identity["session_id"] == wire["session_id"]
                and identity["operation_id"] == wire["operation_id"],
                "execution identity operation mismatch",
            )
            require(
                identity["operation_key"]
                == f"{wire['session_id']}/{wire['operation_id']}",
                "execution operation key mismatch",
            )
            require(
                p["idempotency_key"]
                == f"{wire['session_id']}/{wire['operation_id']}",
                "execution idempotency key mismatch",
            )
            validate_execution_identity(self.root, identity)
        if kind == "op_prepared" and wire["feature_level"] == 3:
            require(p["op_kind"] == "tool", "level 3 preparation must be a tool operation")
            require(
                p["idempotency_key"] == f"{wire['session_id']}/{wire['operation_id']}",
                "prepared execution idempotency key mismatch",
            )
        pair = {
            "turn_started": ("definition_digest", "definition"),
            "op_planned": ("request_digest", "request"),
            "op_prepared": ("request_digest", "request"),
            "op_completed": ("result_digest", "result"),
            "input_applied": ("input_digest", "input"),
        }.get(kind)
        if pair:
            require(p[pair[0]] == self.digest(p[pair[1]]), "embedded digest mismatch")
        if kind == "input_applied":
            self.validate(p["input"], inbox=True)
            proof = p["input_proof"]
            admission = p["input"]["admission_proof"]
            require(
                (proof is None) == (admission is None),
                "input proof admission mismatch",
            )
            if proof is not None and admission is not None:
                validate_proof_signature(
                    proof["signature"], "input_applied.input_proof.signature"
                )
                require(
                    proof["key_id"] == admission["admission_key_id"]
                    and proof["signature"] == admission["admission_signature"]
                    and proof["signed_ms"] == admission["admission_signed_ms"],
                    "input proof does not copy admission proof",
                )


def decode(vector: dict[str, Any]) -> bytes:
    raw = base64.b64decode(vector["bytes_base64"], validate=True)
    require(
        hashlib.sha256(raw).hexdigest() == vector["sha256"], "invalid vector byte hash"
    )
    return raw


def jcs_digest(root: Path, value: Any) -> str:
    result = subprocess.run(
        ["node", str(root / "scripts/verify_jcs.mjs"), "--canonicalize"],
        input=json.dumps([value], ensure_ascii=True, allow_nan=False),
        text=True,
        capture_output=True,
        check=False,
    )
    require(result.returncode == 0, f"canonical encoding failed: {result.stderr[:500]}")
    raw = base64.b64decode(json.loads(result.stdout)[0], validate=True)
    return hashlib.sha256(raw).hexdigest()


def frame_chain(previous: str, seq: int, record_digest: str) -> str:
    return hashlib.sha256(
        bytes.fromhex(previous) + struct.pack(">Q", seq) + bytes.fromhex(record_digest)
    ).hexdigest()


def initial_chain(tenant_id: str, session_id: str) -> str:
    def length_prefixed(value: str) -> bytes:
        raw = value.encode("utf-8")
        return struct.pack(">I", len(raw)) + raw

    return hashlib.sha256(
        b"vv-agent/S1" + length_prefixed(tenant_id) + length_prefixed(session_id)
    ).hexdigest()


def validate_storage_fixtures(
    root: Path, codec: Codec, documents: dict[str, Any]
) -> tuple[int, int]:
    fixtures = root / "fixtures"
    storage = documents["session_storage_envelope.json"]
    storage_schema = documents["session_storage_envelope.schema.json"]
    validate_schema(storage, storage_schema, storage_schema)
    require(storage["status"] == "contract-allocation-only", "storage provenance")

    created_tenants: dict[str, str] = {}
    for node in walk([documents, []]):
        if (
            isinstance(node, dict)
            and node.get("kind") == "session_created"
            and isinstance(node.get("payload"), dict)
            and isinstance(node["payload"].get("principal"), dict)
        ):
            created_tenants[node["session_id"]] = node["payload"]["principal"][
                "tenant_id"
            ]

    accepted_count = rejected_count = 0
    for case in storage["cases"]:
        logical = case["logical_record"]
        digest = jcs_digest(root, logical)
        require(digest == case["logical_record_digest"], "storage logical digest")
        codec.validate(logical)
        envelope = case["envelope"]
        expected_tenant = created_tenants.get(logical["session_id"])
        valid = (
            matches(envelope, storage_schema["$defs"]["Envelope"], storage_schema)
            and envelope.get("record_digest") == digest
            and envelope.get("session_id") == logical["session_id"]
            and envelope.get("tenant_id") == expected_tenant
            and envelope.get("chain_digest")
            == frame_chain(
                case["previous_chain_digest"],
                envelope.get("seq", 0),
                case["logical_record_digest"],
            )
        )
        if envelope.get("seq") == 1:
            valid = valid and case["previous_chain_digest"] == initial_chain(
                expected_tenant, logical["session_id"]
            )
        require(valid == case["accepted"], f"storage case outcome: {case['name']}")
        if case["accepted"]:
            accepted_count += 1
        else:
            rejected_count += 1
    return accepted_count, rejected_count


def validate_lifecycle_fixtures(
    root: Path,
    codec: Codec,
    documents: dict[str, Any],
    catalog: dict[str, Any],
) -> tuple[int, int, int]:
    fixtures = root / "fixtures"
    lifecycle = documents["session_storage_lifecycle.json"]
    schema = documents["session_storage_lifecycle.schema.json"]
    storage = documents["session_storage_envelope.json"]
    validate_schema(lifecycle, schema, schema)
    require(lifecycle["status"] == "contract-allocation-only", "lifecycle provenance")

    accepted_storage = [
        case
        for case in storage["cases"]
        if case["accepted"]
        and case["logical_record"]["session_id"]
        == lifecycle["key_capability"]["session_id"]
    ]
    storage_by_seq = {case["envelope"]["seq"]: case for case in accepted_storage}
    head_case = max(accepted_storage, key=lambda case: case["envelope"]["seq"])
    head = head_case["envelope"]
    key_id = lifecycle["key_capability"]["key_id"]
    require(
        key_id == head_case["logical_record"]["payload"]["workspace"]["key_id"],
        "key capability binding",
    )

    destroy_accepted = destroy_rejected = 0
    for case in lifecycle["destroy_cases"]:
        request = case["request"]
        valid = (
            request["domain"] == "vv-agent/S1/key-destroy"
            and request["tenant_id"] == lifecycle["key_capability"]["tenant_id"]
            and request["key_id"] == key_id
            and case["status"] in {"destroyed", "already_destroyed"}
            and case["evidence_id"] is not None
        )
        require(valid == case["accepted"], f"destroy case outcome: {case['name']}")
        if case["accepted"]:
            destroy_accepted += 1
        else:
            destroy_rejected += 1

    def tombstone_valid(tombstone: dict[str, Any]) -> bool:
        return (
            tombstone["tenant_id"] == head["tenant_id"]
            and tombstone["session_id"] == head["session_id"]
            and tombstone["final_seq"] == head["seq"]
            and tombstone["chain_digest"] == head["chain_digest"]
            and tombstone["key_id"] == key_id
            and tombstone["state"] == "complete"
            and tombstone["scope_root_session_id"] == head["session_id"]
        )

    require(tombstone_valid(lifecycle["forget_tombstone"]), "forget tombstone")
    forget_accepted = forget_rejected = 0
    for case in lifecycle["forget_verification_cases"]:
        require(
            tombstone_valid(case["tombstone"]) == case["accepted"],
            f"forget case outcome: {case['name']}",
        )
        if case["accepted"]:
            forget_accepted += 1
        else:
            forget_rejected += 1

    catalog_keys = {entry["key_id"]: entry for entry in catalog["keys"]}
    catalog_contents = catalog["contents"]

    def export_valid(case: dict[str, Any]) -> bool:
        header = case["header"]
        if not matches(header, schema["$defs"]["ExportHeader"], schema):
            return False
        if (
            header["tenant_id"] != head["tenant_id"]
            or header["session_id"] != head["session_id"]
            or header["head_seq"] != head["seq"]
            or header["chain_digest"] != head["chain_digest"]
        ):
            return False
        lines = case["lines"]
        if any(
            not matches(line, schema["$defs"]["ExportLine"], schema) for line in lines
        ):
            return False
        if header["content_mode"] == "skeleton" and any(
            line["line"] == "content" for line in lines
        ):
            return False
        records = [line for line in lines if line["line"] == "record"]
        inboxes = [line for line in lines if line["line"] == "inbox"]
        checkpoints = [line for line in lines if line["line"] == "checkpoint"]
        manifests = [line for line in lines if line["line"] == "manifest"]
        if len(manifests) != 1 or manifests[0]["head_seq"] != header["head_seq"]:
            return False
        if manifests[0]["record_lines"] != len(records):
            return False
        if manifests[0]["inbox_lines"] != len(inboxes):
            return False
        if manifests[0]["checkpoint_lines"] != len(checkpoints):
            return False
        for line in records:
            record = line["record"]
            envelope = line["storage_envelope"]
            codec.validate(record)
            expected = storage_by_seq.get(envelope["seq"])
            if expected is None:
                return False
            if (
                envelope["record_digest"] != jcs_digest(root, record)
                or envelope["session_id"] != record["session_id"]
                or envelope["chain_digest"] != expected["envelope"]["chain_digest"]
                or envelope["record_digest"] != expected["envelope"]["record_digest"]
            ):
                return False
        for line in inboxes:
            codec.validate(line["input"], inbox=True)
        for line in checkpoints:
            expected = storage_by_seq.get(line["seq"])
            if expected is None or line["chain_digest"] != expected["envelope"]["chain_digest"]:
                return False
        for line in lines:
            if line["line"] != "content":
                continue
            content = catalog_contents.get(line["content_id"])
            if (
                content is None
                or content["key_id"] != line["key_id"]
                or content["value"] != line["decoded_value"]
                or line["key_id"] not in catalog_keys
            ):
                return False
        return True

    export_accepted = export_rejected = 0
    for case in lifecycle["export_cases"]:
        require(export_valid(case) == case["accepted"], f"export case outcome: {case['name']}")
        if case["accepted"]:
            export_accepted += 1
        else:
            export_rejected += 1
    return destroy_accepted + destroy_rejected, forget_accepted + forget_rejected, export_accepted + export_rejected


def validate_trusted_storage(
    root: Path, codec: Codec, fixture: dict[str, Any]
) -> int:
    provenance = fixture["provenance"]
    require(fixture["status"] == "producer-captured", "trusted fixture status")
    require(provenance["producer_capture"] is True, "producer capture provenance")
    require(
        isinstance(provenance.get("source_revision"), str)
        and re.fullmatch(r"[0-9a-f]{40}", provenance["source_revision"]) is not None,
        "producer capture revision",
    )
    require(
        fixture.get("revision") == provenance["source_revision"],
        "trusted fixture revision",
    )
    require(
        isinstance(provenance.get("source_tree_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", provenance["source_tree_sha256"])
        is not None,
        "producer source tree digest",
    )
    require(fixture.get("record_schema_version") == "S1", "record schema capture")
    require(fixture.get("inbox_schema_version") == "S1", "inbox schema capture")
    accepted = {case["name"]: case for case in fixture["accepted_cases"]}
    for case in accepted.values():
        raw = decode(case)
        wire = strict_json_loads(raw.decode("utf-8"))
        require(wire == case["wire"], "trusted wire bytes")
        require(
            case["canonical_json_base64"] == case["bytes_base64"],
            "trusted canonical bytes",
        )
        require(case["canonical_json_utf8_bytes"] == len(raw), "trusted byte count")
        require(case["wire"]["schema_version"] == "S1", "trusted logical schema version")
        require(case["wire"]["feature_level"] == 1, "trusted logical feature level")
        require(
            case["content_refs"] == content_ref_entries(wire),
            f"trusted ContentRef evidence: {case['name']}",
        )
        require(bool(case["content_refs"]), f"trusted case has no ContentRef: {case['name']}")
        require(
            case["producer"].startswith("vv_agent.session.records.")
            and case["producer"].endswith(".encode"),
            f"trusted producer: {case['name']}",
        )
        codec.validate(case["wire"], inbox="record_id" not in case["wire"])
    for case in fixture["rejected_cases"]:
        wire = case_base = accepted[case["base"]]["wire"]
        wire = json.loads(json.dumps(case_base))
        for operation in case["patch"]:
            target: Any = wire
            for part in operation["path"][:-1]:
                target = target[part]
            if operation.get("delete"):
                del target[operation["path"][-1]]
            else:
                target[operation["path"][-1]] = operation["set"]
        try:
            codec.validate(wire, inbox="record_id" not in wire)
        except ValidationError:
            continue
        raise ValidationError(f"trusted negative accepted: {case['name']}")
    return len(fixture["rejected_cases"])


def _catalog_references(value: Any):
    for node in walk(value):
        if (
            isinstance(node, dict)
            and set(node) == {"content_id", "mac", "size", "key_id", "labels"}
            and isinstance(node["content_id"], str)
        ):
            yield node


def _validate_s1_content_owners(
    documents: dict[str, Any], streams: dict[str, Any], contents: dict[str, Any]
) -> set[int]:
    checked_refs: set[int] = set()

    def check(value: Any, tenant_id: str, session_id: str) -> None:
        require(isinstance(session_id, str) and bool(session_id), "missing S1 fixture session owner")
        for reference in _catalog_references(value):
            _captured_content_entry(contents, reference, (tenant_id, session_id))
            checked_refs.add(id(reference))

    def check_rows(rows: Any) -> None:
        for row in rows:
            session_id = row["session_id"]
            for node in walk(row):
                if not isinstance(node, dict) or node.get("schema_version") != "S1":
                    continue
                if "record_id" in node:
                    require(node["session_id"] == session_id, "S1 fixture record owner mismatch")
                    if node["kind"] == "session_created":
                        require(
                            node["payload"]["principal"]["tenant_id"] == S1_CAPTURE_TENANT,
                            "S1 fixture principal tenant mismatch",
                        )
                elif "input_id" in node:
                    require(node["actor"]["tenant_id"] == S1_CAPTURE_TENANT, "S1 fixture actor tenant mismatch")
            check(row, S1_CAPTURE_TENANT, session_id)

    vectors = documents["session_codec_vectors.json"]["vectors"]
    for kind, stream in (("record", "session_records.jsonl"), ("inbox", "session_inbox.jsonl")):
        # An inbox wire omits its session ID. The producer's vector wrapper
        # retains it, and the JSONL stream must contain the same wires in order.
        rows = [v for v in vectors if v["type"] == kind]
        wires = streams[stream]
        require(wires == [row["wire"] for row in rows], f"S1 fixture stream mismatch: {stream}")
        for wire, row in zip(wires, rows, strict=True):
            check(wire, S1_CAPTURE_TENANT, row["session_id"])
    check_rows(vectors)
    check_rows(documents["session_invalid.json"]["source_records"])
    check_rows(documents["session_compaction.json"]["vectors"])
    for case in documents["session_semantics.json"]["cases"]:
        if next(_catalog_references(case), None) is not None:
            check_rows((case,))
    for session_id, rows in documents[S1_PROJECTION_CAPTURE]["source_records"].items():
        check_rows({"session_id": session_id, "wire": row["wire"]} for row in rows)
    for entry in contents.values():
        check(entry["value"], entry["tenant_id"], entry["session_id"])
    return checked_refs


def _captured_content_entry(
    contents: dict[str, Any], reference: dict[str, Any], scope: tuple[str, str]
) -> dict[str, Any]:
    content_id = reference["content_id"]
    entry = contents.get(content_id)
    require(entry is not None and "tenant_id" in entry, f"missing scoped S1 content: {content_id}")
    require(
        (entry["tenant_id"], entry["session_id"], entry["key_id"]) == (*scope, reference["key_id"]),
        f"S1 content owner mismatch: {content_id}",
    )
    return entry


def validate_content_catalog(
    root: Path,
    documents: dict[str, Any],
    streams: dict[str, Any],
    catalog: dict[str, Any],
) -> None:
    require(
        catalog["status"] == "synthetic-contract-fixture", "content catalog provenance"
    )
    capture = documents[S1_CONTENT_CAPTURE]
    contents = dict(catalog["contents"])
    keys = _catalog_keys(catalog)
    frames = {}
    require(
        set(capture) == {"schema_version", "status", "keys", "contents"}
        and capture["schema_version"] == "vv-agent.session-content-capture.v1"
        and capture["status"] == "deterministic-test-fixture",
        "S1 content capture provenance",
    )
    capture_keys = _catalog_keys(capture)
    require(
        not keys.keys() & capture_keys.keys(),
        "S1 content capture repeats a synthetic key",
    )
    require(
        not contents.keys() & capture["contents"].keys(),
        "S1 content capture repeats a synthetic reference",
    )
    require(bool(capture["contents"]), "empty S1 content capture")
    scopes: dict[str, tuple[str, str]] = {}
    for content_id, entry in capture["contents"].items():
        require(
            set(entry)
            == {"tenant_id", "session_id", "key_id", "value"},
            "S1 content capture shape",
        )
        tenant_id, session_id, key_id = (
            entry["tenant_id"],
            entry["session_id"],
            entry["key_id"],
        )
        require(
            all(isinstance(v, str) and v for v in (tenant_id, session_id, key_id)),
            "S1 content capture scope",
        )
        require(
            scopes.setdefault(key_id, (tenant_id, session_id))
            == (tenant_id, session_id),
            "S1 content capture key spans scopes",
        )
        frames[content_id] = {
            "domain": "vv-agent/S1/content-mac",
            "framing_version": 1,
            "purpose": "content-ref",
            "tenant_id": tenant_id,
            "session_id": session_id,
        }
    require(
        scopes.keys() == capture_keys.keys(), "S1 content capture key inventory"
    )
    checked_refs = _validate_s1_content_owners(documents, streams, capture["contents"])
    contents.update(capture["contents"])
    keys.update(capture_keys)
    refs_by_id: dict[str, list[dict[str, Any]]] = {}
    current_documents = {
        name: document
        for name, document in documents.items()
        if document.get("historical_contract_version") != "39.0.0"
        and name
        not in {
            "session_content_catalog.json",
            "trusted_storage_s1.json",
            S1_CONTENT_CAPTURE,
        }
    }
    captured_values = [entry["value"] for entry in capture["contents"].values()]
    for reference in _catalog_references([current_documents, streams, captured_values]):
        content_id = reference["content_id"]
        if content_id in frames:
            require(id(reference) in checked_refs, f"missing S1 fixture reference owner: {content_id}")
        refs_by_id.setdefault(content_id, []).append(reference)
    require(
        refs_by_id.keys() <= contents.keys(),
        f"unresolved content references: {sorted(refs_by_id.keys() - contents.keys())[:5]}",
    )
    require(frames.keys() <= refs_by_id.keys(), "unreferenced S1 content capture")
    items = sorted(contents.items())
    plaintexts = jcs_batch(root, [entry["value"] for _, entry in items])
    framed_bytes = (
        dict(zip(frames, jcs_batch(root, list(frames.values())), strict=True))
        if frames
        else {}
    )
    for (content_id, entry), plaintext in zip(items, plaintexts, strict=True):
        require(entry["key_id"] in keys, f"missing content key: {content_id}")
        mac_input = (
            framed_bytes[content_id] + b"\0" + plaintext
            if content_id in framed_bytes
            else plaintext
        )
        expected = hmac.new(
            keys[entry["key_id"]],
            mac_input,
            hashlib.sha256,
        ).hexdigest()
        for reference in refs_by_id.get(content_id, []):
            require(
                reference["key_id"] == entry["key_id"], f"content key: {content_id}"
            )
            require(reference["mac"] == expected, f"content MAC: {content_id}")
            require(reference["size"] == len(plaintext), f"content size: {content_id}")


def _catalog_keys(catalog: dict[str, Any]) -> dict[str, bytes]:
    keys = {}
    for entry in catalog["keys"]:
        key_id = entry["key_id"]
        require(
            set(entry) == {"key_id", "key_base64"} and key_id not in keys,
            "content catalog key shape",
        )
        raw = base64.b64decode(entry["key_base64"], validate=True)
        require(len(raw) == 32, "content catalog key length")
        keys[key_id] = raw
    return keys


def hydrate_content_refs(
    value: Any, catalog: dict[str, Any], *, scope: tuple[str, str] | None = None
) -> Any:
    contents = catalog["contents"]
    if (
        isinstance(value, dict)
        and set(value) == {"content_id", "mac", "size", "key_id", "labels"}
    ):
        if scope is not None:
            entry = _captured_content_entry(contents, value, scope)
            return hydrate_content_refs(entry["value"], catalog, scope=scope)
        entry = contents.get(value["content_id"])
        if entry is not None and entry["key_id"] == value["key_id"]:
            return hydrate_content_refs(entry["value"], catalog)
    if isinstance(value, dict):
        return {key: hydrate_content_refs(item, catalog, scope=scope) for key, item in value.items()}
    if isinstance(value, list):
        return [hydrate_content_refs(item, catalog, scope=scope) for item in value]
    return value


def validate_logical_compaction_vectors(
    fixture: dict[str, Any], catalog: dict[str, Any]
) -> None:
    sources = {
        (wire["session_id"], wire["record_id"]): wire
        for wire in fixture["source_records"]
    }
    mutations = {
        "source_digest": "0" * 64,
        "prefix_ids": ["forged"],
        "tail_ids": ["forged"],
        "replacement": [],
        "evidence_manifest": {"artifacts": [], "cursors": [], "forged": True},
    }
    seen = set()
    for vector in fixture["logical_vectors"]:
        sid, mutation = vector["session_id"], vector["mutation"]
        field = mutation["field"]
        label = vector["rejection_class"]
        require(
            sid in {"summary", "micro"}
            and field in mutations
            and label == f"{sid}_compaction_{field}"
            and vector["layer"] == "logical_fold"
            and label not in seen
            and mutation["value"] == mutations[field],
            f"invalid logical compaction mutation: {label}",
        )
        seen.add(label)
        prefix = [sources.get((sid, record_id)) for record_id in vector["prefix_ids"]]
        source = sources.get((sid, vector["source_record_id"]))
        require(
            bool(prefix)
            and all(prefix)
            and prefix[0]["kind"] == "session_created"
            and len(vector["prefix_ids"]) == len(set(vector["prefix_ids"]))
            and vector["source_record_id"] not in vector["prefix_ids"]
            and source is not None
            and source["kind"] == "context_compacted"
            and source["payload"]["mode"] == sid,
            f"unretained logical compaction source: {label}",
        )
        payload = hydrate_content_refs(source["payload"], catalog, scope=(S1_CAPTURE_TENANT, sid))
        require(
            field in payload and payload[field] != mutation["value"],
            f"no-op logical compaction mutation: {label}",
        )
        reasons = {
            "source_digest": "compaction source mismatch",
            "prefix_ids": "compaction identities mismatch",
            "tail_ids": "compaction identities mismatch",
            "replacement": "replacement differs from accepted receipt"
            if sid == "summary"
            else "invalid micro replacement",
            "evidence_manifest": "compaction evidence mismatch",
        }
        require(
            vector["reason"] == reasons[field],
            f"logical compaction rejection reason: {label}",
        )
    require(
        seen
        == {
            f"{sid}_compaction_{field}"
            for sid in ("summary", "micro")
            for field in mutations
        },
        "logical compaction coverage",
    )


def validate_counting_evidence(
    body: Any,
    record_schema: dict[str, Any],
    binding_digest: str,
    expected_digests: set[str],
) -> None:
    json_value(body)
    validate_schema(body, record_schema["$defs"]["CompactionCountingEvidence"])
    require(body["tokenizer_binding_digest"] == binding_digest, "counting evidence binding")
    digests = [row["input_digest"] for row in body["observations"]]
    require(digests == sorted(set(digests)), "counting evidence observation order or duplicate")
    require(bool(digests) and set(digests) == expected_digests, "counting evidence input coverage")


def validate_compaction_counting(
    root: Path, record_schema: dict[str, Any], document: dict[str, Any]
) -> None:
    require(document["contract_version"] == "42.0.0", "counting evidence allocation contract version")
    require(document["status"] == "contract-allocation-only", "counting evidence status")
    require(
        document["provenance"]["producer_capture"] is False
        and document["provenance"]["adoption_evidence"] is False,
        "counting evidence provenance",
    )
    binding = document["tokenizer_binding"]
    validate_schema(binding, record_schema["$defs"]["TokenizerBinding"])
    require(binding["counting_method"] == "tokenizer", "counting evidence method")
    modes = document["modes"]
    require(set(modes) == {"summary", "emergency", "micro"}, "counting evidence modes")
    requests = [row for mode in modes.values() for row in mode["count_requests"]]
    def preimage(messages: Any) -> dict[str, Any]:
        return {
            "domain": "vv-agent/S1/compaction-count-input",
            "framing_version": 1,
            "messages": messages,
        }

    distinctions = document["digest_preimage_cases"]
    distinct_messages = [case[view] for case in distinctions for view in ("logical", "projected")]
    encoded_binding, *encoded = jcs_batch(
        root, [binding, *(preimage(row["messages"]) for row in requests), *map(preimage, distinct_messages)]
    )
    binding_digest = hashlib.sha256(encoded_binding).hexdigest()
    for row, raw in zip(requests, encoded[: len(requests)], strict=True):
        require(row["input_digest"] == hashlib.sha256(raw).hexdigest(), "count request digest")
    expected_distinctions = [
        case[f"{view}_digest"] for case in distinctions for view in ("logical", "projected")
    ]
    require(
        [hashlib.sha256(raw).hexdigest() for raw in encoded[len(requests) :]] == expected_distinctions,
        "logical and projected count request digests",
    )
    for mode in modes.values():
        totals = {}
        for row in mode["count_requests"]:
            digest, tokens = row["input_digest"], row["tokens"]
            require(
                type(tokens) is int and totals.setdefault(digest, tokens) == tokens,
                "conflicting fixture measurements",
            )
        body = mode["body"]
        validate_counting_evidence(body, record_schema, binding_digest, set(totals))
        require(
            {row["input_digest"]: row["tokens"] for row in body["observations"]} == totals,
            "counting evidence measurements",
        )


def validate_compaction_counting_producer(root: Path, capture: dict[str, Any]) -> int:
    provenance = capture["provenance"]
    require(
        capture["schema_version"] == "vv-agent.session-compaction-counting-producer-capture.v1"
        and capture["contract_version"] == "41.1.0"
        and capture["status"] == "producer-captured"
        and provenance["producer_capture"] is True
        and provenance["source_worktree_dirty"] is False
        and provenance["adoption_evidence"] is False
        and provenance["producer_repository"] == "https://github.com/AndersonBY/vv-agent"
        and provenance["store"] == "SQLite file"
        and all(
            re.fullmatch(r"[0-9a-f]{40}", provenance[name])
            for name in ("source_revision", "source_tree", "generator_revision", "contract_revision")
        ),
        "counting producer provenance",
    )
    modes = capture["modes"]
    require(set(modes) == {"summary", "emergency", "micro"}, "counting producer modes")
    for mode, case in modes.items():
        wires = [strict_json_loads(decode(row).decode("utf-8")) for row in case["ledger_prefix"]]
        codec = Codec(root, wires)
        for wire in wires:
            codec.validate(wire)
        owner = case["owner"]
        receipt = wires[-1]
        require(
            owner["tenant_id"] == "default"
            and owner["session_id"] == f"fixture/a17/{mode}"
            and owner["record_seq"] == len(wires)
            and owner["owner"] == f"record:{len(wires)}"
            and owner["slot"] == "counting_evidence"
            and owner["record_id"] == receipt["record_id"]
            and receipt["kind"] == "context_compacted"
            and receipt["feature_level"] == 4
            and receipt["payload"]["mode"] == mode
            and receipt["payload"]["counting_evidence"] == owner["ref"],
            f"counting producer/{mode}: receipt owner or scope",
        )
        start_seq = case["turn_started_seq"]
        require(0 < start_seq < len(wires), f"counting producer/{mode}: turn start order")
        start = wires[start_seq - 1]
        binding = case["binding_jcs"]["sha256"]
        require(
            start["kind"] == "turn_started"
            and start["turn_id"] == receipt["turn_id"]
            and start["payload"]["input_ids"] == ["initial"]
            and start["payload"]["requirements"]["level"] == 4
            and start["payload"]["tokenizer_binding"] == case["tokenizer_binding"],
            f"counting producer/{mode}: owning turn or binding",
        )
        admissions = [
            wire["payload"]["input"]
            for wire in wires[:start_seq - 1]
            if wire["kind"] == "input_applied" and wire["payload"]["input"]["input_id"] == "initial"
        ]
        require(
            len(admissions) == 1
            and admissions[0]["requirements"]["level"] == 4
            and f"tokenizer:{binding}" in admissions[0]["requirements"]["capabilities"],
            f"counting producer/{mode}: selected level-4 bound",
        )
        requests = case["count_requests"]
        counts = {row["input_digest"]: row["tokens"] for row in requests}
        require(
            len(counts) == len(requests)
            and all(
                row["input_digest"] == row["jcs"]["sha256"] and type(row["tokens"]) is int
                for row in requests
            )
            and list(dict.fromkeys(case["request_order"])) == list(counts),
            f"counting producer/{mode}: measured request identity or order",
        )
        body = case["body"]
        validate_counting_evidence(body, codec.record_schema, binding, set(counts))
        require(
            {row["input_digest"]: row["tokens"] for row in body["observations"]} == counts,
            f"counting producer/{mode}: measured count mismatch",
        )
        require(
            re.fullmatch(r"[0-9a-f]{64}", case["ciphertext_sha256"]) is not None,
            f"counting producer/{mode}: ciphertext digest",
        )
    result = subprocess.run(
        ["node", str(root / "scripts/verify_jcs.mjs"), "--verify-counting-producer"],
        input=json.dumps(capture, ensure_ascii=True, allow_nan=False),
        capture_output=True,
        text=True,
        check=False,
    )
    require(result.returncode == 0, f"counting producer verification failed: {result.stderr[:1000]}")
    return len(modes)


def validate_w3_producer_capture(root: Path, capture: dict[str, Any]) -> int:
    directory = root / "fixtures/execution_worker_w3_producer"
    provenance = capture["provenance"]
    require(
        capture["schema_version"] == "vv-agent.execution-worker-w3-producer-capture.v1"
        and capture["contract_version"] == "43.0.1"
        and capture["status"] == "producer-captured"
        and provenance["producer_repository"]
        == "https://github.com/AndersonBY/vv-agent"
        and provenance["producer_capture"] is True
        and provenance["adoption_evidence"] is False
        and provenance["source_worktree_dirty"] is False
        and all(
            re.fullmatch(r"[0-9a-f]{40}", provenance[field])
            for field in ("source_revision", "source_tree", "contract_revision")
        )
        and re.fullmatch(r"[0-9a-f]{64}", provenance["plan_sha256"]),
        "W3 producer capture provenance",
    )
    exports = capture["exports"]
    require(set(exports) == {"sqlite", "postgres"}, "W3 producer capture backends")
    require(
        exports["sqlite"]["sha256"] != exports["postgres"]["sha256"],
        "W3 producer exports must be distinct",
    )
    record_schema, storage_schema, inbox_schema = (
        load_json(root / "fixtures" / f"session_{kind}.schema.json")
        for kind in ("record", "storage_envelope", "inbox")
    )
    for backend, source in exports.items():
        label = f"W3 producer/{backend}"
        engine = source["engine"]
        require(
            source["pytest_node"]
            == "tests/session/test_w3_recovery.py::"
            f"test_independent_signed_first_input_drives_without_resubmission[{backend}]"
            and engine["name"] == backend
            and (
                engine["transport"] == "file"
                and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", engine["version"])
                if backend == "sqlite"
                else engine["transport"] == "tcp"
                and engine["version_num"] // 10000 == 17
            ),
            f"{label}: source node or SQL transport",
        )
        raw = (directory / f"{backend}.jsonl").read_bytes()
        require(
            hashlib.sha256(raw).hexdigest() == source["sha256"],
            f"{label}: capture bytes",
        )
        header, *body, manifest = [
            strict_json_loads(line) for line in raw.decode("utf-8").splitlines()
        ]
        head = source["cold_head"]
        tenant, session_id = head["tenant_id"], head["session_id"]
        require(
            (tenant, session_id, head["key_id"], head["final_seq"])
            == ("default", "w3-command", "w3-recovery-test", 25)
            and header
            == {
                "line": "header",
                "export_version": 1,
                "storage_major": "S1",
                "content_mode": "skeleton",
                "tenant_id": tenant,
                "session_id": session_id,
                "head_seq": 25,
                "chain_digest": head["chain_digest"],
            }
            and manifest
            == {
                "line": "manifest",
                "head_seq": 25,
                "chain_digest": head["chain_digest"],
                "record_lines": 25,
                "checkpoint_lines": 25,
                "inbox_lines": 2,
            }
            and Counter(row["line"] for row in body)
            == {"record": 25, "checkpoint": 25, "inbox": 2},
            f"{label}: content-free export or cold head",
        )
        records = [row for row in body if row["line"] == "record"]
        wires = [row["record"] for row in records]
        chain = initial_chain(tenant, session_id)
        chains = []
        for seq, (row, canonical) in enumerate(
            zip(records, jcs_batch(root, wires), strict=True), 1
        ):
            wire, envelope = row["record"], row["storage_envelope"]
            validate_schema(wire, record_schema)
            validate_schema(
                envelope, storage_schema["$defs"]["Envelope"], storage_schema
            )
            digest = hashlib.sha256(canonical).hexdigest()
            chain = frame_chain(chain, seq, digest)
            chains.append((seq, chain))
            require(
                set(row) == {"line", "record", "storage_envelope"}
                and wire["record_id"] == record_id(wire)
                and wire["session_id"] == session_id
                and (
                    envelope["tenant_id"],
                    envelope["session_id"],
                    envelope["seq"],
                    envelope["record_digest"],
                    envelope["chain_digest"],
                )
                == (tenant, session_id, seq, digest, chain),
                f"{label}: record identity, chain or scope",
            )
        checkpoints = [row for row in body if row["line"] == "checkpoint"]
        require(
            chain == head["chain_digest"]
            and [(row["seq"], row["chain_digest"]) for row in checkpoints] == chains,
            f"{label}: checkpoints or final chain",
        )
        inbox = [row for row in body if row["line"] == "inbox"]
        for row in inbox:
            validate_schema(row["input"], inbox_schema)
        first, lookup = inbox
        require(
            first["input_seq"] == 1
            and first["input"]["input_id"] == "publisher-first"
            and first["input"]["kind"] == "user"
            and lookup["input"]["kind"] == "provider_evidence"
            and lookup["input"]["feature_level"] == 3,
            f"{label}: original publisher input and level-3 lookup",
        )
        for row in inbox:
            seq = row["consumed_seq"]
            require(
                type(seq) is int and 1 <= seq <= len(wires),
                f"{label}: inbox consumption sequence",
            )
            applied = wires[seq - 1]
            require(
                applied["kind"] == "input_applied"
                and applied["payload"]["input"] == row["input"],
                f"{label}: committed original inbox stub",
            )
        launch = source["single_test_registry_launch"]
        command = [
            row
            for row in records
            if row["record"]["operation_id"] == launch["operation_id"]
        ]
        require(
            [row["record"]["kind"] for row in command]
            == ["op_planned", "op_prepared", "op_started", "op_completed"],
            f"{label}: original command transition",
        )
        plan, prepared, started, completed = [row["record"] for row in command]
        epochs = [row["storage_envelope"]["writer_epoch"] for row in command]
        terminals = [row for row in records if row["record"]["kind"] == "turn_ended"]
        require(len(terminals) == 1, f"{label}: single turn terminal")
        terminal = terminals[0]
        turn_id = f"{session_id}/turn/publisher-first"
        require(
            launch["effect_started"] is True
            and launch["attempt"] == 1
            and all(
                lookup["input"]["payload"][key] == launch[key]
                for key in ("operation_id", "attempt", "request_digest")
            )
            and all(
                wire["attempt"] == 1 and wire["turn_id"] == turn_id
                for wire in (plan, prepared, started, completed)
            )
            and plan["feature_level"] == prepared["feature_level"] == 3
            and plan["payload"]["execution_identity"]["execution_id"]
            == launch["execution_id"]
            and all(
                wire["payload"]["idempotency_key"] == launch["idempotency_key"]
                for wire in (plan, prepared)
            )
            and all(
                wire["payload"]["request_digest"] == launch["request_digest"]
                for wire in (plan, prepared, completed)
            )
            and completed["payload"]["execution_started"] is True
            and len(set(epochs[:3])) == 1
            and epochs[0] < epochs[-1] <= terminal["storage_envelope"]["writer_epoch"]
            and command[-1]["storage_envelope"]["seq"]
            < terminal["storage_envelope"]["seq"]
            and terminal["record"]["turn_id"] == turn_id
            and terminal["record"]["payload"]["status"] == "completed"
            and terminal["record"]["payload"]["unconfirmed_operations"] == []
            and {"operation_id": launch["operation_id"], "attempt": 1}
            in terminal["record"]["payload"]["adopted_results"],
            f"{label}: original launch binding and takeover terminal",
        )
    return len(exports)


def validate_gateway_w5(fixture: dict[str, Any], schema: dict[str, Any]) -> int:
    check_schema_keywords(schema)
    require(
        fixture["schema_version"] == "vv-agent.gateway-w5-vectors.v1"
        and fixture["contract_version"] == "44.2.0"
        and fixture["status"] == "contract-allocation-only"
        and fixture["provenance"]
        == {"producer_capture": False, "adoption_evidence": False},
        "W5 allocation provenance",
    )

    def validate_frame(frame: dict[str, Any]) -> None:
        json_value(frame)
        validate_schema(frame, schema)
        if frame["kind"] == "delta":
            require(
                frame["nextOffset"] - frame["startOffset"]
                == len(frame["delta"].encode("utf-8")),
                "W5 delta does not advance by its UTF-8 bytes",
            )

    for frame in fixture["valid_frames"]:
        validate_frame(frame)
    for case in fixture["invalid_frames"]:
        try:
            validate_frame(case["frame"])
        except ValidationError:
            continue
        raise ValidationError(f"W5 invalid frame was accepted: {case['reason']}")
    return len(fixture["producer_cases"])


def validate_audit_protocol(fixture: dict[str, Any], schema: dict[str, Any]) -> int:
    """Validate allocation vectors for the durable audit consumer and sinks."""
    check_schema_keywords(schema)
    validate_schema(fixture, schema)
    require(
        fixture["status"] == "contract-allocation-only"
        and fixture["consumer"]
        == {
            "name": "audit",
            "delivery": "at_least_once",
            "cursor_ack": "after_sink_accept",
            "deduplication_key": ["session_id", "seq"],
            "batch_boundary": "whole_commit",
            "requires_execution_lease": False,
        },
        "audit consumer boundary",
    )
    accepted = [case for case in fixture["events"] if case["accepted"]]
    previous = None
    for case in accepted:
        event = case["event"]
        canonical = jcs_bytes(Path(__file__).resolve().parents[1], event)
        require(
            base64.b64encode(canonical).decode("ascii") == case["canonical_bytes_base64"]
            and hashlib.sha256(canonical).hexdigest() == case["event_digest"],
            f"audit canonical bytes: {case['name']}",
        )
        expected_previous = (
            initial_chain(event["tenant_id"], event["session_id"])
            if event["seq"] == 1
            else previous
        )
        require(expected_previous is not None, "audit chain starts at seq 1")
        require(
            event["chain_digest"]
            == frame_chain(expected_previous, event["seq"], event["record_digest"]),
            f"audit chain: {case['name']}",
        )
        previous = event["chain_digest"]
    rejected = [case for case in fixture["events"] if not case["accepted"]]
    require(rejected and rejected[0]["reason"], "audit negative chain vector")
    by_name = {case["name"]: case for case in fixture["delivery_cases"]}
    require(
        by_name["ack_after_sink"]["cursor_advance"]
        and not by_name["sink_failure_retries"]["cursor_advance"]
        and by_name["duplicate_same_bytes"]["cursor_advance"]
        and not by_name["duplicate_conflicting_bytes"]["cursor_advance"],
        "audit ACK and deduplication boundaries",
    )
    return len(fixture["events"]) + len(fixture["delivery_cases"])

def validate_session_fixtures(root: Path) -> dict[str, int]:
    fixtures = root / "fixtures"
    documents = {p.name: load_json(p) for p in fixtures.glob("*.json")}
    # This scoped capture has its own signed prefix and evidence body, outside the shared content catalog.
    counting_capture = documents.pop("session_compaction_counting_producer.json")
    streams = {
        p.name: [strict_json_loads(line) for line in p.read_text().splitlines()]
        for p in fixtures.glob("*.jsonl")
    }
    invalid = documents["session_invalid.json"]["vectors"]
    decoded = []
    for vector in invalid:
        try:
            decoded.append(strict_json_loads(decode(vector).decode("utf-8")))
        except (ValueError, UnicodeError):
            pass
    codec = Codec(root, [documents, streams, decoded])
    catalog = documents["session_content_catalog.json"]
    counts = Counter()
    counts["content_trust_decision_cases"] = validate_content_trust(root, documents["content_trust.json"])
    counts["gateway_w5_producer_cases"] = validate_gateway_w5(
        documents["gateway_w5.json"], documents["gateway_w5.schema.json"]
    )
    counts["gateway_w5_captured_transports"] = validate_w5_capture(load_json(root / W5_CAPTURE))
    counts["audit_protocol_cases"] = validate_audit_protocol(
        documents["audit_protocol.json"], documents["audit_protocol.schema.json"]
    )
    historical_documents = {
        name
        for name, document in documents.items()
        if document.get("historical_contract_version") == "39.0.0"
    }
    require(
        historical_documents == HISTORICAL_SESSION_FIXTURES,
        "historical session fixture inventory mismatch",
    )
    current_documents = {
        name: document
        for name, document in documents.items()
        if name not in historical_documents
    }
    validate_content_catalog(root, documents, streams, catalog)
    capture = documents[S1_CONTENT_CAPTURE]
    catalog = {
        "contents": catalog["contents"] | capture["contents"],
        "keys": catalog["keys"] + capture["keys"],
    }
    validate_logical_compaction_vectors(documents["session_invalid.json"], catalog)
    validate_compaction_counting(
        root, codec.record_schema, documents["session_compaction_counting.json"]
    )
    counts["counting_producer_modes"] = validate_compaction_counting_producer(root, counting_capture)
    require(bool(documents[S1_PROJECTION_CAPTURE]["sessions"]), "empty S1 projection capture")
    storage_cases = validate_storage_fixtures(root, codec, documents)
    lifecycle_cases = validate_lifecycle_fixtures(root, codec, documents, catalog)
    trusted_negatives = validate_trusted_storage(
        root, codec, documents["trusted_storage_s1.json"]
    )
    w3_report = validate_execution_worker_w3(root)
    w3_report["w3_producer_backends"] = validate_w3_producer_capture(
        root, load_json(fixtures / "execution_worker_w3_producer/provenance.json")
    )
    for node in walk([current_documents, streams]):
        if not isinstance(node, dict) or not isinstance(node.get("kind"), str):
            continue
        if "record_id" in node and "payload" in node:
            try:
                codec.validate(node)
            except ValidationError as exc:
                raise ValidationError(f"record {node['record_id']}: {exc}") from exc
            counts["records"] += 1
        elif "input_id" in node and "available_ms" in node:
            codec.validate(node, inbox=True)
            counts["inbox_items"] += 1
    vectors = documents["session_codec_vectors.json"]["vectors"]
    require(
        all(v["type"] in {"record", "inbox"} for v in vectors),
        "unknown codec vector type",
    )
    records = [v["wire"] for v in vectors if v["type"] == "record"]
    incoming = [v["wire"] for v in vectors if v["type"] == "inbox"]
    inventory = {
        "record_kinds": {r["kind"] for r in records},
        "inbox_kinds": {i["kind"] for i in incoming},
        "boundary_stages": {
            r["payload"]["stage"] for r in records if r["kind"] == "boundary_recorded"
        },
        "handle_variants": {
            r["payload"]["handle"]["kind"] for r in records if r["kind"] == "op_parked"
        },
    }
    coverage = documents["session_codec_vectors.json"]["coverage"]
    for key, expected in zip(
        inventory, (RECORD_KINDS, INBOX_KINDS, BOUNDARY_STAGES, HANDLE_VARIANTS)
    ):
        require(
            inventory[key] == expected == set(coverage[key]),
            f"incomplete coverage: {key}",
        )
        require(
            all(type(v) is int and v > 0 for v in coverage[key].values()),
            f"invalid coverage counts: {key}",
        )
    require(
        all(type(v) is int and v > 0 for v in coverage["optional_fields"].values()),
        "optional coverage",
    )
    classes = set()
    for vector in invalid:
        label, layer = vector["rejection_class"], vector["layer"]
        require(label not in classes, f"duplicate rejection class: {label}")
        classes.add(label)
        raw = decode(vector)
        if layer in {"fold", "admission", "input_conflict"}:
            require(
                bool(vector.get("reason")), f"missing {layer} rejection reason: {label}"
            )
            if layer == "fold":
                require(bool(vector.get("prefix_ids")), f"missing fold prefix: {label}")
                source_ids = {
                    r["record_id"]
                    for r in documents["session_invalid.json"]["source_records"]
                }
                require(
                    set(vector["prefix_ids"]) <= source_ids,
                    f"unretained fold prefix: {label}",
                )
            else:
                require(
                    bool(vector.get("audit_record_id")),
                    f"missing admission audit: {label}",
                )
                if layer == "input_conflict":
                    original = next(
                        r
                        for r in documents["session_invalid.json"]["source_records"]
                        if r["session_id"] == vector["session_id"]
                        and r["record_id"] == vector["audit_record_id"]
                    )
                    incoming = strict_json_loads(raw.decode("utf-8"))
                    require(
                        original["payload"]["input"]["input_id"]
                        == incoming["input_id"],
                        "conflict input identity",
                    )
                    require(
                        original["payload"]["input"] != incoming,
                        "conflict needs changed payload",
                    )
            continue
        require(
            layer in {"codec", "inbox_codec", "constructor"},
            f"unknown rejection layer: {layer}",
        )
        if layer == "constructor":
            require(
                vector.get("mutation") in {"non_string_key", "non_json_host_object"},
                f"unknown constructor mutation: {label}",
            )
        try:
            wire = strict_json_loads(raw.decode("utf-8"))
            if layer == "constructor":
                if vector.get("mutation") == "non_string_key":
                    wire["payload"]["request"][1] = "value"
                elif vector.get("mutation") == "non_json_host_object":
                    wire["payload"]["request"]["host"] = object()
            codec.validate(wire, inbox=layer == "inbox_codec")
        except (ValidationError, ValueError, UnicodeError):
            continue
        raise ValidationError(f"accepted invalid {layer} vector: {label}")
    require(
        {
            "missing_version",
            "stale_version",
            "unknown_version",
            "malformed_version",
            "float_integer",
            "boolean_integer",
            "duplicate_member",
            "embedded_digest",
            "wrong_identity",
            "trailing_newline_hash",
            "closed_reserved_metadata",
            "closed_task_metadata",
            "closed_child_task_metadata",
            "stale_inbox_version",
            "missing_provider_usage",
            "extra_provider_field",
            "null_provider_usage",
            "nonobject_provider_usage",
        }
        <= classes,
        "codec negative coverage",
    )
    for name in ("session_semantics.json", "session_recovery.json"):
        cases = documents[name]["cases"]
        require(bool(cases), f"empty {name}")
        require(
            len({c["case"] for c in cases}) == len(cases), f"duplicate case in {name}"
        )
    require(
        bool(documents["session_projection.json"]["sessions"]),
        "empty session projections",
    )
    require(
        bool(documents["session_compaction.json"]["vectors"]),
        "empty compaction vectors",
    )
    require(
        all(
            v["wire"]["kind"] == "context_compacted"
            for v in documents["session_compaction.json"]["vectors"]
        ),
        "invalid compaction vector kind",
    )
    app = documents["app_server_protocol.json"]
    require(app["protocol_version"] == "v5", "App Server version mismatch")
    require(bool(app["transcripts"]), "empty App Server transcripts")
    require(len(app["schemas"]["jsonSchema"]) == 26, "App Server JSON bundle coverage")
    require(
        len(app["schemas"]["typescript"]) == 25, "App Server TypeScript bundle coverage"
    )
    statuses = [
        "idle",
        "running",
        "provider_running",
        "child_running",
        "user_wait",
        "approval_wait",
        "retry_backoff",
        "suspended",
        "terminal",
        "archived",
        "closed",
    ]
    for source in app["schemas"]["jsonSchema"].values():
        for node in walk(strict_json_loads(source)):
            if isinstance(node, dict) and "enum" in node and "archived" in node["enum"]:
                require(node["enum"] == statuses, "inconsistent thread status enum")
    return {
        **counts,
        "codec_vectors": len(vectors),
        "invalid_vectors": len(invalid),
        "storage_envelope_cases": sum(storage_cases),
        "storage_lifecycle_cases": sum(lifecycle_cases),
        "trusted_negative_cases": trusted_negatives,
        **w3_report,
    }
