# Local cross-repository gate

From the Contract checkout, run the shared gate against clean Contract and
Python commits. Docker supplies the same PostgreSQL 17 service as Actions over
loopback TCP. The runner requires Node.js 22, uv, the Python patch version
pinned in `scripts/.python-version`, and PostgreSQL
client tools. Keep the test plan outside both checkouts.

```bash
contract_sha=$(git rev-parse HEAD)
python_sha=$(git -C ../vv-agent rev-parse HEAD)
uv run --no-project --python "$(cat scripts/.python-version)" python scripts/cross_repository_conformance.py \
  --contract-root . --python-root ../vv-agent \
  --contract-sha "$contract_sha" --python-sha "$python_sha" \
  --start-postgres --plan-file /tmp/vv-agent-conformance-plan.json
```

The runner checks the release artifact, locked dependencies, interpreters,
database, static checks and collected node IDs. Use `--plan-only` to stop after
collection. A full run executes simulation smoke and the install matrix first,
then the serial pytest targets and finally the parallel shards. Failed cases
print their node IDs and tracebacks immediately, and each shard retains a full
log. After an ordinary pytest failure, a local run finishes the serial targets
and all parallel shards, reports the failed targets, and exits with an error.
Actions stops at the first failing test. Interruptions, collection errors and
runner failures stop either run immediately.

The local SQLite smoke requires 1,000 seeds in less than 60 seconds. The
standard GitHub runner repeats the same 1,000 seeds and invariant checks and
records its elapsed time separately. The command watchdog is 90 seconds
locally and 300 seconds on Actions. The complete Actions job has a two-hour
limit, including setup and both pytest phases.
The cross-repository install matrix builds with the backend pinned in
`scripts/wheel-build.requirements.txt` and constrains wheel dependencies to the
selected Python checkout's `uv.lock`. The wheel metadata still selects the
dependencies installed for each extra. The standalone Python install matrix
resolves packages against the index using the wheel metadata alone.
For a release run, push the selected commits and add `--trigger-ci` to the
local command. After every local gate succeeds, it dispatches the same commits
and plan digest to Actions. Use `--github-ref` to select the branch containing
the matching workflow.

When CI fails, check out its two exact commits and pass the run's digest to
`--expected-plan-sha`. Reproduce the failed node or command locally with the
same PostgreSQL service first. Fix reproducible failures and rerun the local
gate. Reserve Actions debugging for a demonstrated difference in the runner
environment, service or permissions.

## Current verified pair

The current verified pair is Python
`1ddc6715f23a995e01914507aa43724b6d004470` with Contract
`d32c3a83bfc6dc0ce6de35bd04c8b3b501ba50b1`. Its canonical plan SHA is
`82ec8676edc8f57b42a2da5fc1e873de2173de55e6055a7183afdb10e56a7208`, and the
official [cross-repository run](https://github.com/AndersonBY/vv-agent-contract/actions/runs/48936077390)
passed and recorded central adoption. The Python [release run](https://github.com/AndersonBY/vv-agent/actions/runs/48941403125)
published v1.2.0. Keep this pair as the evidence baseline; reproduce any new
failure locally against its exact commits before debugging Actions.

## Contract 39 history

Contract 39.0.0 and Python P1 revision `54a437d1298ddcf400d7ec83f72bf508385ff9aa`
passed [central conformance](https://github.com/AndersonBY/vv-agent-contract/actions/runs/45292964817).
See the [verified support matrix](https://github.com/AndersonBY/vv-agent-contract/blob/f3a036e397d36c85b26aa0318105c236c31b8799/support-matrix.json)
and [release notes with the SQLite and PostgreSQL campaign results](https://github.com/AndersonBY/vv-agent-contract/blob/f3a036e397d36c85b26aa0318105c236c31b8799/docs/release-39.0.0.md).
The dedicated [P1 campaign](../.github/workflows/trusted-p1-campaign.yml)
continues to use those exact Contract and Python revisions. Current
cross-repository runs require a local gate and an explicit dispatch.
