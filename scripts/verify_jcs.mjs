#!/usr/bin/env node

import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(process.env.CONTRACT_ROOT ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."));

function fail(message) {
  throw new Error(message);
}

function canonicalize(value) {
  if (value === null || typeof value === "boolean") {
    return JSON.stringify(value);
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) {
      fail("JCS does not allow non-finite numbers");
    }
    return JSON.stringify(value);
  }
  if (typeof value === "string") {
    for (let index = 0; index < value.length; index += 1) {
      const code = value.charCodeAt(index);
      if (code >= 0xd800 && code <= 0xdbff) {
        const next = value.charCodeAt(index + 1);
        if (!(next >= 0xdc00 && next <= 0xdfff)) {
          fail("JCS does not allow unpaired UTF-16 surrogates");
        }
        index += 1;
      } else if (code >= 0xdc00 && code <= 0xdfff) {
        fail("JCS does not allow unpaired UTF-16 surrogates");
      }
    }
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map(canonicalize).join(",")}]`;
  }
  if (typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .map((key) => `${canonicalize(key)}:${canonicalize(value[key])}`)
      .join(",")}}`;
  }
  fail(`JCS does not allow ${typeof value}`);
}

function verifyVector(label, value, vector) {
  const actual = vectorValues(value);
  for (const [field, observed] of Object.entries(actual)) {
    if (vector[field] !== observed) {
      fail(`${label}: ${field} mismatch: expected ${vector[field]}, observed ${observed}`);
    }
  }
}

function vectorValues(value) {
  const bytes = Buffer.from(canonicalize(value), "utf8");
  return {
    canonical_json_base64: bytes.toString("base64"),
    canonical_json_utf8_bytes: bytes.length,
    sha256: crypto.createHash("sha256").update(bytes).digest("hex"),
  };
}

function sha256(bytes) {
  return crypto.createHash("sha256").update(bytes).digest("hex");
}
function readFixture(name) {
  return JSON.parse(fs.readFileSync(path.join(ROOT, "fixtures", name), "utf8"));
}
function decode(vector, label) {
  const bytes = Buffer.from(vector.bytes_base64, "base64");
  if (bytes.toString("base64") !== vector.bytes_base64 || sha256(bytes) !== vector.sha256) {
    fail(`${label}: invalid base64 or byte hash`);
  }
  return bytes;
}
function recordId(wire) {
  const p = wire.payload;
  switch (wire.kind) {
    case "session_created": return `session/${wire.session_id}/created`;
    case "turn_started": return `turn/${wire.turn_id}/started`;
    case "turn_ended": return `turn/${wire.turn_id}/ended`;
    case "turn_parked": return `turn/${wire.turn_id}/wait/${p.interaction_id}`;
    case "input_applied": return `input/${p.input.input_id}/applied`;
    case "boundary_recorded": return `turn/${wire.turn_id}/boundary/${p.stage}/${p.boundary_id}`;
    case "context_compacted": return `compact/${p.source_digest}/${p.mode}${p.summary_operation_id === null ? "" : `/${p.summary_operation_id}`}`;
    case "usage_observed": return `usage/${p.meter_id}/${p.observation}`;
    default: {
      const suffix = wire.kind === "op_completed" ? "result" : wire.kind.slice(3);
      return `op/${wire.operation_id}/${wire.attempt}/${suffix}${wire.kind === "op_parked" ? `/${p.phase}` : ""}`;
    }
  }
}
function nestedDigests(wire, label) {
  const p = wire.payload;
  const pairs = {
    turn_started: [[p.definition_digest, p.definition]],
    op_planned: [[p.request_digest, p.request]],
    op_prepared: [[p.request_digest, p.request]],
    op_completed: [[p.result_digest, p.result]],
    input_applied: [[p.input_digest, p.input]],
  }[wire.kind] ?? [];
  const child = p.attributes?.child_admission;
  if (child) pairs.push([child.definition_digest, child.definition]);
  for (const [expected, value] of pairs) {
    if (vectorValues(value).sha256 !== expected) fail(`${label}: nested digest mismatch`);
  }
}
function verifyFact(vector, label, value, bytes = decode(vector, label)) {
  const canonical = Buffer.from(canonicalize(value), "utf8");
  if (!bytes.equals(canonical)) fail(`${label}: canonical bytes mismatch`);
  if (vector.canonical_json_base64 !== undefined && vector.canonical_json_base64 !== bytes.toString("base64")) {
    fail(`${label}: canonical base64 mismatch`);
  }
  if (vector.canonical_json_utf8_bytes !== undefined && vector.canonical_json_utf8_bytes !== bytes.length) {
    fail(`${label}: canonical byte count mismatch`);
  }
  if (value?.record_id !== undefined) {
    const id = recordId(value);
    if (value.record_id !== id || (vector.record_id !== undefined && vector.record_id !== id)) {
      fail(`${label}: record_id mismatch`);
    }
    nestedDigests(value, label);
  }
}
function walk(value, visit, label = "root") {
  visit(value, label);
  if (Array.isArray(value)) value.forEach((child, index) => walk(child, visit, `${label}[${index}]`));
  else if (value && typeof value === "object") {
    for (const [key, child] of Object.entries(value)) walk(child, visit, `${label}.${key}`);
  }
}
function verifyFacts(fixture, name) {
  walk(fixture, (v, label) => {
    if (!v || typeof v !== "object" || !v.bytes_base64) return;
    const bytes = decode(v, `${name}/${label}`);
    if (label.endsWith(".artifact")) return;
    const decoded = JSON.parse(bytes.toString("utf8"));
    let value = v.wire ?? v.definition;
    if (value === undefined) {
      value = label.endsWith(".rejected_request") ? decoded : Object.fromEntries(Object.keys(decoded).map(key => [key, v[key]]));
    }
    verifyFact(v, `${name}/${label}`, value, bytes);
  });
}
function verifyPrompts() {
  const fixture = readFixture("prompt_bundle.json");
  const scenarios = new Map();
  for (const scenario of fixture.scenarios) {
    const sections = scenario.output.sections ?? [
      ...(scenario.input.instruction_bundle?.sections ?? []),
      ...(scenario.input.compiler_owned_sections ?? []),
      ...(scenario.input.provider_fragments ?? []).toSorted((a,b) =>
        (a.priority ?? 100) - (b.priority ?? 100) ||
        Number(a.stable === false) - Number(b.stable === false) ||
        (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)).map(({priority, ...section}) => section),
    ];
    scenarios.set(scenario.id, sections);
    if (scenario.output.flat_prompt !== sections.map(x => x.text).join("\n\n")) fail(`prompt/${scenario.id}: flat text`);
    if (scenario.output.stable_hash !== vectorValues(sections.filter(x => x.stable)).sha256) fail(`prompt/${scenario.id}: stable hash`);
    if (scenario.output.section_ids && canonicalize(scenario.output.section_ids) !== canonicalize(sections.map(x => x.id))) fail(`prompt/${scenario.id}: section order`);
  }
  for (const vector of fixture.stable_hash_vectors) {
    verifyVector(`prompt/${vector.scenario_ref}`, scenarios.get(vector.scenario_ref).filter(x => x.stable), vector);
  }
  for (const projection of fixture.provider_projection.projection_cases) {
    const sections = scenarios.get(projection.scenario_ref);
    let boundary = 0;
    while (boundary < sections.length && sections[boundary].stable) boundary++;
    boundary = boundary > 0 ? boundary - 1 : null;
    const expected = projection.mode === "flatten_only"
      ? {system_message: {role:"system", content:sections.map(x => x.text).join("\n\n")}, cache_control_fields:[]}
      : {system_blocks:sections.map((x,i) => ({type:"text",text:x.text + (i+1 < sections.length ? "\n\n" : ""), ...(i===boundary ? {cache_control:{type:"ephemeral"}} : {})})), cache_boundary_block_index:boundary};
    if (canonicalize(expected) !== canonicalize(projection.expected)) fail(`prompt/${projection.name}: provider projection`);
  }
  const definition = readFixture("run_definition.json");
  for (const vector of definition.golden_cases) {
    verifyFact(vector, `definition/${vector.name}`, vector.definition);
    if (vector.definition_digest !== vector.sha256) fail(`definition/${vector.name}: digest`);
  }
  walk(definition, value => {
    if (!value?.sections || !value.stable_hash) return;
    if (value.stable_hash !== vectorValues(value.sections.filter(x => x.stable)).sha256) fail("definition: prompt hash");
  });
}
function verifyToolResults() {
  const fixture = readFixture("bounded_tool_result.json");
  for (const result of Object.values(fixture.canonical_results)) {
    if (result.truncated && (Buffer.byteLength(result.content, "utf8") !== result.visible_bytes || result.visible_bytes > result.original_bytes)) fail("tool result: preview bytes");
    if (result.artifact && !new RegExp(fixture.artifact_contract.path.pattern).test(result.artifact.path)) fail("tool result: artifact path");
  }
  if (fixture.bash_contract.head_chars + Array.from(fixture.bash_contract.omission_marker).length + fixture.bash_contract.tail_chars !== fixture.bash_contract.preview_limit_chars) fail("tool result: preview allocation");
  for (const projection of fixture.tool_message_projection.cases) {
    const result = fixture.canonical_results[projection.result_ref];
    const recovery = Object.fromEntries(fixture.tool_message_projection.recovery_fields.filter(key => key in result).map(key => [key, result[key]]));
    const expected = result.truncated ? `${result.content}\n${canonicalize({vv_agent_recovery:recovery})}` : result.content;
    if (projection.expected_message !== expected) fail(`tool result/${projection.name}: recovery projection`);
  }
}

function verifyExecutionWorkerW3() {
  const fixture = readFixture("execution_worker_w3.json");
  const environmentFields = [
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
  ];
  const environmentFact = value => Object.fromEntries(
    environmentFields.map(field => [field, value[field]])
  );
  const capabilitiesDigest = value => sha256(
    Buffer.from(canonicalize(environmentFact(value)), "utf8")
  );
  if (fixture.environment.capabilities_digest !== null && fixture.environment.capabilities_digest !== capabilitiesDigest(fixture.environment)) {
    fail("W3 environment capabilities digest");
  }

  for (const vector of fixture.identity_vectors) {
    const fact = {
      domain: fixture.framing.execution_id.domain,
      framing_version: fixture.framing.execution_id.framing_version,
      operation_key: vector.identity.operation_key,
      tenant_id: vector.identity.tenant_id,
      environment_id: vector.identity.environment_id,
    };
    const canonical = Buffer.from(canonicalize(fact), "utf8");
    const preimage = canonical;
    if (vector.canonical_json_base64 !== canonical.toString("base64")) fail(`W3 identity/${vector.name}: canonical bytes`);
    if (vector.canonical_json_utf8_bytes !== canonical.length) fail(`W3 identity/${vector.name}: byte count`);
    if (vector.preimage_base64 !== preimage.toString("base64")) fail(`W3 identity/${vector.name}: preimage`);
    if (vector.execution_id !== sha256(preimage) || vector.identity.execution_id !== sha256(preimage)) fail(`W3 identity/${vector.name}: digest`);
    for (const variant of vector.excluded_context_variants) {
      const variantFact = { ...fact, ...variant };
      const variantCanonical = Buffer.from(canonicalize({
        domain: variantFact.domain,
        framing_version: variantFact.framing_version,
        operation_key: variantFact.operation_key,
        tenant_id: variantFact.tenant_id,
        environment_id: variantFact.environment_id,
      }), "utf8");
      if (sha256(variantCanonical) !== vector.execution_id) fail(`W3 identity/${vector.name}: excluded context changed identity`);
    }
  }

  for (const vector of fixture.command_digest_vectors) {
    if (vector.environment.capabilities_digest !== null && vector.environment.capabilities_digest !== capabilitiesDigest(vector.environment)) fail(`W3 command/${vector.name}: environment digest`);
    const fact = {
      domain: fixture.framing.command_digest.domain,
      framing_version: fixture.framing.command_digest.framing_version,
      purpose: fixture.framing.command_digest.purpose,
      tenant_id: vector.tenant_id,
      session_id: vector.session_id,
      command_spec: vector.command_spec,
      environment: vector.environment,
      operational_policy: vector.operational_policy,
    };
    const canonical = Buffer.from(canonicalize(fact), "utf8");
    const preimage = canonical;
    if (vector.canonical_json_base64 !== canonical.toString("base64")) fail(`W3 command/${vector.name}: canonical bytes`);
    if (vector.canonical_json_utf8_bytes !== canonical.length) fail(`W3 command/${vector.name}: byte count`);
    if (vector.preimage_base64 !== preimage.toString("base64")) fail(`W3 command/${vector.name}: preimage`);
    const digest = crypto.createHmac("sha256", Buffer.from(vector.session_data_key_base64, "base64")).update(preimage).digest("hex");
    if (vector.command_digest !== digest) fail(`W3 command/${vector.name}: HMAC`);
  }

  const statuses = fixture.lookup_results.map(item => item.result.status);
  if (canonicalize(statuses) !== canonicalize(["not_started", "running", "exited", "unknown"])) fail("W3 lookup status order");
  if (canonicalize(fixture.provider_outcomes) !== canonicalize({ not_started: null, running: "Accepted", exited: "Definitive", unknown: "Unknown" })) fail("W3 provider outcome mapping");
  const running = fixture.lookup_results.find(item => item.result.status === "running");
  if (typeof running.result.outcome.yield_on_steer !== "boolean") fail("W3 Accepted outcome missing yield_on_steer");
}

function countInputPreimage(messages) {
  return { domain: "vv-agent/S1/compaction-count-input", framing_version: 1, messages };
}

function verifyCompactionCounting() {
  const fixture = readFixture("session_compaction_counting.json");
  const digest = value => sha256(Buffer.from(canonicalize(value), "utf8"));
  const inputDigest = messages => digest(countInputPreimage(messages));
  const bindingDigest = digest(fixture.tokenizer_binding);
  for (const [mode, { count_requests, body }] of Object.entries(fixture.modes)) {
    if (body.tokenizer_binding_digest !== bindingDigest) fail(`compaction counting/${mode}: binding digest`);
    for (const { messages, input_digest } of count_requests) {
      if (input_digest !== inputDigest(messages)) fail(`compaction counting/${mode}: input digest`);
    }
  }
  for (const vector of fixture.digest_preimage_cases) {
    if (vector.logical_digest !== inputDigest(vector.logical) ||
        vector.projected_digest !== inputDigest(vector.projected)) {
      fail(`compaction counting/${vector.name}: logical or projected input digest`);
    }
  }
}

function verifyCompactionCountingProducer(capture) {
  const keyId = "vv-agent-a17-capture-fixture-ed25519-v1";
  const publicKey = "TXinInq+fAvZvAI2Mc0jtcJsCNTjeQ2GAJ39k7VgC8E=";
  if (capture.signer.key_id !== keyId || capture.signer.public_key !== publicKey) fail("counting producer signer");
  const key = crypto.createPublicKey({
    key: { kty: "OKP", crv: "Ed25519", x: Buffer.from(publicKey, "base64").toString("base64url") },
    format: "jwk",
  });
  const jcs = value => Buffer.from(canonicalize(value), "utf8");
  function verifySignature(label, signed, scope) {
    const { signature, ...fields } = signed;
    const bytes = Buffer.from(signature, "base64");
    if (fields.key_id !== keyId || bytes.toString("base64") !== signature ||
        !crypto.verify(null, jcs({ ...fields, ...scope }), key, bytes)) {
      fail(`${label}: signature`);
    }
  }
  function lengthPrefixed(text) {
    const raw = Buffer.from(text, "utf8");
    const length = Buffer.alloc(4);
    length.writeUInt32BE(raw.length);
    return Buffer.concat([length, raw]);
  }
  const modes = ["summary", "emergency", "micro"];
  for (const [modeIndex, mode] of modes.entries()) {
    const label = `counting producer/${mode}`;
    const item = capture.modes[mode];
    const { tenant_id, session_id, ref } = item.owner;
    const scope = { tenant_id, session_id };
    verifyFact(item.binding_jcs, `${label}/binding`, item.tokenizer_binding);
    verifyFact(item.body_jcs, `${label}/body`, item.body);
    for (const request of item.count_requests) {
      verifyFact(request.jcs, `${label}/request`, countInputPreimage(request.messages));
    }
    // The deterministic key comes from the public S1 fixture stream at the mode's offset.
    const keyOffset = modeIndex * 1024;
    const fixtureBytes = index => crypto.createHash("sha256")
      .update(`vv-agent-s1-fixture-content:${keyOffset + index}`).digest();
    const body = decode(item.body_jcs, `${label}/body`);
    const macFrame = jcs({
      domain: "vv-agent/S1/content-mac", framing_version: 1, purpose: "content-ref", ...scope,
    });
    const mac = crypto.createHmac("sha256", fixtureBytes(3)).update(macFrame)
      .update(Buffer.from([0])).update(body).digest("hex");
    if (ref.mac !== mac || ref.size !== body.length || ref.key_id !== `key_${fixtureBytes(1).toString("base64url")}`) {
      fail(`${label}: owner evidence MAC, size or key`);
    }
    let chain = sha256(Buffer.concat([
      Buffer.from("vv-agent/S1"), lengthPrefixed(tenant_id), lengthPrefixed(session_id),
    ]));
    const wires = item.ledger_prefix.map((row, index) => {
      const wire = JSON.parse(decode(row, `${label}/record`).toString("utf8"));
      verifyFact(row, `${label}/record`, wire);
      if (row.seq !== index + 1 || wire.session_id !== session_id) fail(`${label}: ledger sequence or scope`);
      const seq = Buffer.alloc(8);
      seq.writeBigUInt64BE(BigInt(row.seq));
      chain = sha256(Buffer.concat([Buffer.from(chain, "hex"), seq, Buffer.from(row.sha256, "hex")]));
      return wire;
    });
    if (item.checkpoint.seq !== wires.length || item.checkpoint.chain_digest !== chain) fail(`${label}: checkpoint chain`);
    verifySignature(`${label}/checkpoint`, item.checkpoint, { domain: "vv-agent/S1/checkpoint", ...scope });
    const applications = wires.slice(0, item.turn_started_seq - 1).filter(wire =>
      wire.kind === "input_applied" && wire.payload.input.input_id === "initial");
    if (applications.length !== 1) fail(`${label}: initial admission`);
    const { input, input_proof } = applications[0].payload;
    verifySignature(`${label}/admission`, input_proof, {
      domain: "vv-agent/S1/input", ...scope, input_id: input.input_id,
      body_digest: sha256(jcs({ ...input, admission_proof: null })),
    });
  }
}

function verifyW3ProducerCaptures() {
  const directory = "execution_worker_w3_producer";
  const capture = readFixture(`${directory}/provenance.json`);
  const keyId = "w3-recovery-test";
  const publicKey = "ZcU/2p0asYNOyEAT1qzztrlTF9ZrpnB7kScRtQdbI84=";
  if (capture.signer.key_id !== keyId || capture.signer.public_key !== publicKey) fail("W3 producer signer");
  const key = crypto.createPublicKey({
    key: { kty: "OKP", crv: "Ed25519", x: Buffer.from(publicKey, "base64").toString("base64url") },
    format: "jwk",
  });
  const jcs = value => Buffer.from(canonicalize(value), "utf8");
  function verifySignature(label, fields, signature) {
    const bytes = Buffer.from(signature, "base64");
    if (fields.key_id !== keyId || bytes.length !== 64 || bytes.toString("base64") !== signature ||
        !crypto.verify(null, jcs(fields), key, bytes)) fail(`${label}: signature`);
  }
  for (const backend of ["sqlite", "postgres"]) {
    const label = `W3 producer/${backend}`;
    const raw = fs.readFileSync(path.join(ROOT, "fixtures", directory, `${backend}.jsonl`));
    const rows = raw.toString("utf8").trimEnd().split("\n").map(line => JSON.parse(line));
    const source = capture.exports[backend];
    if (!raw.equals(Buffer.from(rows.map(canonicalize).join("\n") + "\n", "utf8")) || sha256(raw) !== source.sha256) {
      fail(`${label}: canonical export bytes or digest`);
    }
    const [header] = rows;
    const { tenant_id, session_id } = source.cold_head;
    if (header.tenant_id !== tenant_id || header.session_id !== session_id) fail(`${label}: signature scope`);
    const scope = { tenant_id, session_id };
    const records = rows.filter(row => row.line === "record");
    for (const row of rows) {
      if (row.line === "checkpoint") {
        const { line, signature, ...fields } = row;
        verifySignature(`${label}/checkpoint`, { domain: "vv-agent/S1/checkpoint", ...scope, ...fields }, signature);
      } else if (row.line === "inbox") {
        const { input, input_seq, received_ms, consumed_seq } = row;
        const { admission_key_id: key_id, admission_signed_ms: signed_ms, admission_signature: signature } = input.admission_proof;
        const body_digest = sha256(jcs({ ...input, admission_proof: null }));
        verifySignature(`${label}/admission`, {
          domain: "vv-agent/S1/input", ...scope, input_id: input.input_id, input_seq,
          received_ms, body_digest, key_id, signed_ms,
        }, signature);
        const applied = records[consumed_seq - 1].record.payload.input_proof;
        if (!jcs(applied).equals(jcs({ input_seq, received_ms, key_id, signed_ms, signature }))) {
          fail(`${label}: committed admission proof does not match the inbox`);
        }
      }
    }
  }
}

if (process.argv.includes("--write")) fail("Producer fixtures are immutable here; regenerate them at source");
const verifyCountingProducer = process.argv.includes("--verify-counting-producer");
if (process.argv.includes("--verify-w3-producer")) {
  verifyW3ProducerCaptures();
} else if (process.argv.includes("--canonicalize") || verifyCountingProducer) {
  let source = "";
  process.stdin.setEncoding("utf8");
  for await (const chunk of process.stdin) source += chunk;
  const values = JSON.parse(source);
  if (verifyCountingProducer) verifyCompactionCountingProducer(values);
  else process.stdout.write(JSON.stringify(values.map(value => Buffer.from(canonicalize(value), "utf8").toString("base64"))));
} else {
  const codec = readFixture("session_codec_vectors.json");
  for (const [index, vector] of codec.vectors.entries()) verifyFact(vector, `codec/${index}`, vector.wire);
  const trustedStorage = readFixture("trusted_storage_s1.json");
  for (const vector of trustedStorage.accepted_cases) {
    verifyFact(vector, `trusted-storage-s1/${vector.name}`, vector.wire);
  }
  const diagnostics = readFixture("session_record_diagnostics.json").canonical;
  for (const kind of ["record", "inbox"]) {
    const bytes = Buffer.from(diagnostics[`${kind}_utf8`], "utf8");
    const value = JSON.parse(bytes.toString("utf8"));
    if (!bytes.equals(Buffer.from(canonicalize(value), "utf8")) || sha256(bytes) !== diagnostics[`${kind}_sha256`]) {
      fail(`record diagnostics/${kind}: canonical bytes or digest mismatch`);
    }
    if (kind === "record" && value.record_id !== recordId(value)) fail("record diagnostics: record identity");
  }
  for (const [index, vector] of readFixture("session_invalid.json").vectors.entries()) decode(vector, `invalid/${index}`);
  for (const name of ["session_semantics.json", "session_recovery.json", "session_projection.json", "session_compaction.json", "host_summary_requests.json", "app_server_protocol.json", "model_rejection.json"]) verifyFacts(readFixture(name), name);
  verifyFacts(readFixture("session_projection_s1.json"), "session_projection_s1.json");
  for (const vector of readFixture("app_server_observable.json").actionAdmission.commandIdCases) {
    const value = {schema_version:"vv-agent.controller-command-id.v1", thread_id:vector.threadId, turn_id:vector.turnId, action_id:vector.actionId};
    verifyFact(vector, `action/${vector.name}`, value);
    const bytes = Buffer.from(canonicalize(value), "utf8");
    const length = Buffer.alloc(8);
    length.writeBigUInt64BE(BigInt(bytes.length));
    const actual = sha256(Buffer.concat([Buffer.from(value.schema_version), Buffer.from([0]), length, bytes]));
    if (vector.expectedCommandId !== actual) fail(`action/${vector.name}: action identity`);
  }
  const app = readFixture("app_server_protocol.json");
  const reply = app.transcripts.find(x => x.request?.method === "turn/action");
  const params = reply.request.params;
  const value = {schema_version:"vv-agent.controller-command-id.v1", thread_id:params.threadId, turn_id:params.turnId, action_id:params.actionId};
  const bytes = Buffer.from(canonicalize(value), "utf8");
  const length = Buffer.alloc(8); length.writeBigUInt64BE(BigInt(bytes.length));
  if ("controller/" + sha256(Buffer.concat([Buffer.from(value.schema_version), Buffer.from([0]), length, bytes])) !== app.facts.child_reply_command_id) fail("app: child reply identity");
  verifyPrompts();
  verifyToolResults();
  verifyExecutionWorkerW3();
  verifyW3ProducerCaptures();
  verifyCompactionCounting();
  verifyCompactionCountingProducer(readFixture("session_compaction_counting_producer.json"));
  process.stdout.write(`JCS verified: ${codec.vectors.length} session vectors, W3 identity, command bytes and producer signatures, compaction count digests and producer signatures, record diagnostic bytes, invalid byte hashes, nested digests, action identities, projections and prompts\n`);
}
