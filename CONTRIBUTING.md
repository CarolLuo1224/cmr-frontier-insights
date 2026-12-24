# 参与贡献

欢迎补充信源、词表、评分判据、采集器与前端能力。开始前请先读 [合规清单](docs/sources-compliance.md)。

## 本地开发

```bash
python -m unittest discover -s tests -v
python -m src pipeline --offline
python -m src serve --port 8765
```

项目坚持**零外部依赖**（Python 3.10+ 标准库即可运行），新增功能尽量不引入 pip 包；若确需引入，请说明必要性并同时更新 `.github/workflows/ci.yml`。

## 常见贡献方向

1. **新增信源**：在 `config/sources.yaml` 注册通道，写清 `kind` / `weight` / `region` / `compliance`；若为 RSS 桥，只接已授权地址，令牌放 `.env`。单通道新增请在 `tests/` 附离线样例测试。
2. **扩充词表**：`config/taxonomy.yaml` 中补元素别名、材料体系、机理、政策文号或机构；避免把易混淆缩写写进流映射（逗号分隔的中文别名请用引号包裹）。
3. **校准评分**：修改 `config/scoring.yaml`、`prompts/select_score.md` 或 `prompts/arbitration.md` 后，至少跑一遍离线回归并附 3–5 条正反例对照。
4. **新增采集器**：在 `src/collectors/` 实现 `collect(channel, since, ua) -> list[Item]`，并在 `src/collectors/base.py` 注册 `kind`。单源失败必须捕获异常，不能中断整条流水线。

## 提交规范

- `feat:` 新能力、`fix:` 修复、`docs:` 文档、`config:` 信源或词表、`test:` 测试、`chore:` 工程配置；
- 不提交 `.env`、API Key、桥令牌、SQLite 数据库；
- PR 描述请写明：解决了什么问题、如何验证、是否涉及版权或合规边界。
