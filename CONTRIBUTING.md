# 贡献指南

## 开发环境

需要 Python 3.11 或更高版本，使用 `uv` 管理依赖。

```bash
uv sync
sh scripts/install-hooks.sh
uv run ruff check novel_engine tests scripts
uv run ruff format --check novel_engine tests scripts
uv run pytest
uv run --with pytest-cov pytest --cov=novel_engine
python scripts/check_docs.py
```

`pre-commit` 在每次提交前运行 `ruff` 与 `pytest`。不想安装钩子时，手动运行上面的检查命令。

持续集成要求总覆盖率不低于 80%，并检查文档相对链接、构建制品与安全扫描。

## 分支

| 前缀 | 用途 |
|:--|:--|
| `feat/` | 新增能力 |
| `fix/` | 修正缺陷 |
| `refactor/` | 调整结构，行为不变 |
| `test/` | 增加或修正测试 |
| `docs/` | 修改文档 |
| `chore/` | 工程配置、依赖与脚本 |
| `hotfix/` | 紧急修正，从 `main` 切出 |

`main` 保存已发布或待发布的稳定代码，`develop` 是集成分支。功能分支从 `develop` 切出，合并回 `develop`；发布流程见 [`docs/RELEASE.md`](docs/RELEASE.md)。

## 提交

提交信息使用 Conventional Commits，描述用中文。

```text
feat: 增加场景时钟
fix: 修正道具账本在转移后的持有人
docs: 补充评审预算说明
test: 覆盖姓名近形字替换
```

一次提交只做一件事。提交不修改版本号与 `CHANGELOG.md`，版本号与变更日志在发布时由 `scripts/release.py` 生成，一个版本包含若干提交。提交前运行：

```bash
uv run ruff check novel_engine tests scripts
uv run ruff format --check novel_engine tests scripts
uv run pytest
```

## 代码约定

- 配置驱动：题材内容放在配置包里，引擎代码不包含具体题材逻辑。
- 快速失败：配置错误、状态矛盾与解析失败当场报错，不做静默回退。
- 状态单一来源：黑板保存运行时状态，场景、道具、姓名与时间各自有账本。
- 测试先行：新增行为先写测试，再改实现。
- 仓库约束：包必须有说明，库代码不打印调试信息，不留未完成标记，不裸捕获异常，单个模块不超过 1200 行，类型标记随包发布。`tests/test_repository.py` 负责检查。

## 配置包

引擎不自带类型包。贡献配置包时，把完整的堆叠目录放在独立路径，附一份最小示例与校验结果：

```bash
uv run novel-engine genre --stack your-genre --stacks path/to/stacks
```

## 提交拉取请求

- 拉取请求标题使用 Conventional Commits，例如 `feat: 增加场景时钟`。
- 说明解决的问题、改动范围与验证方式。
- 关联相关议题。
- 保持提交历史线性，合并时压缩无关提交。
- 不提交 `projects/`、`outputs/`、`.cache/`、`.scratch/` 等运行数据。
