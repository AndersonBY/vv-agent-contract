# Local cross-repository gate

From the Contract checkout, run the shared gate against clean Contract and
Python commits. Docker supplies the same PostgreSQL 17 service as Actions over
loopback TCP. The runner requires Node.js 22, uv, Python 3.12 and PostgreSQL
client tools. Keep the test plan outside both checkouts.

```bash
contract_sha=$(git rev-parse HEAD)
python_sha=$(git -C ../vv-agent rev-parse HEAD)
python3 scripts/cross_repository_conformance.py \
  --contract-root . --python-root ../vv-agent \
  --contract-sha "$contract_sha" --python-sha "$python_sha" \
  --start-postgres --plan-file /tmp/vv-agent-conformance-plan.json
```

The runner checks the release artifact, locked dependencies, database, and
collected node IDs before executing the shards, serial gates, simulation
smoke, static checks and install matrix. Use `--plan-only` to inspect collection.
For a release run, push the selected commits and add `--trigger-ci` to the
local command. After every local gate succeeds, it dispatches the same commits
and plan digest to Actions. Use `--github-ref` to select the branch containing
the matching workflow.

When CI fails, check out its two exact commits and pass the run's digest to
`--expected-plan-sha`. Reproduce the failed node or command locally with the
same PostgreSQL service first. Fix reproducible failures and rerun the local
gate. Reserve Actions debugging for a demonstrated difference in the runner
environment, service or permissions.
