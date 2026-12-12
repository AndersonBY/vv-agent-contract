# vv-agent-contract

语言无关的公共行为、canonical fixtures 和严格 wire schema 契约。Contract 45.0.0 是当前已验证的正式版本，
定义 App Server v5 的 W6b 声明式策略边界和 W8 审计导出。Python adoption 已通过中央 conformance 门禁；Rust 冻结在已验证的
23.0.0 / 0.21.x。[发布说明](docs/release-45.0.0.md)

实现通过 contract.lock.json 锁定精确版本、revision、artifact 与 manifest 摘要；
vendored snapshot 只能由同步脚本生成。共享行为先在本仓库定义，再由真实 producer
与质量门禁证明。HEAD 只保留一个当前形状，Git 保存历史。

```bash
python3 scripts/contractctl.py validate
node scripts/verify_jcs.mjs
python3 -m unittest discover -s tests
python3 scripts/contractctl.py build --output-dir dist
```

- [Parity](docs/parity-contract.md)
- [Session kernel](docs/session-kernel.md)
- [Consumers and projections](docs/session-consumers.md)
- [App Server](docs/session-kernel.md#app-server)
- [W5 网络网关](docs/gateway-w5.md)
- [Model accounting](docs/model-call-accounting.md)
- [Budgets](docs/run-budgets.md)
- [Prompts and tool recovery](docs/prompt-bundles-and-tool-results.md)
- [Tool metadata](docs/tool-metadata-and-telemetry.md)
- [内容信任和严格策略](docs/content-trust.md)
- [Authoring and adoption](docs/change-workflow.md)
- [Version policy](docs/versioning-policy.md)

W8 审计导出契约见 [docs/audit-w8.md](docs/audit-w8.md)，已包含在 Contract 45.0.0 的 Python adoption 验证中。
