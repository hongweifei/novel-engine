# 发布流程

## 分支

| 分支 | 用途 |
|:--|:--|
| `main` | 已发布的稳定代码，只接收发布提交与紧急修正 |
| `develop` | 集成分支，功能合并后先进入这里 |
| `feat/*` | 功能分支，从 `develop` 切出 |
| `fix/*` | 修正分支，从 `develop` 切出 |
| `hotfix/*` | 紧急修正，从 `main` 切出，合并回 `main` 与 `develop` |

功能改动通过拉取请求合入 `develop`，合并时压缩为一个提交，保持历史线性。发布时由发布脚本把 `develop` 快进到 `main`。

## 提交与版本

一次提交只做一件事，提交信息遵循 Conventional Commits，描述用中文。功能提交不修改版本号，也不修改 `CHANGELOG.md`；版本号与变更日志只在发布时写入。一个版本因此包含若干提交，而不是一个提交对应一个版本。

| 提交类型 | 变更日志分组 | 版本影响 |
|:--|:--|:--|
| `feat` | 新增 | 次版本 |
| `fix` | 修复 | 修订版本 |
| `perf`、`refactor`、`style`、`revert` | 变更 | 修订版本 |
| `docs` | 文档 | 修订版本 |
| `test`、`build`、`ci`、`chore` | 工程与测试 | 修订版本 |
| 带 `!` 的破坏性提交 | 破坏性变更 | `0.x` 升次版本；`1.0` 起升主版本 |

`chore(release)` 提交由发布脚本生成，不进入变更日志。

## 版本号

版本号遵循语义化版本，同时写在四处，缺一不可：

- `pyproject.toml` 的 `version`。
- `novel_engine/__init__.py` 的 `__version__`。
- `uv.lock` 中 `novel-engine` 的版本。
- `CHANGELOG.md` 的最新条目。

`scripts/check_release.py` 在持续集成中校验这四处一致；标签推送时还会校验标签名与版本号一致。

## 发布

发布在 `develop` 上进行，先演练再执行：

```bash
uv run python scripts/release.py --dry-run
uv run python scripts/release.py
```

脚本依次完成：

1. 检查工作区干净、位于 `develop` 分支。
2. 读取上一个 `v*` 标签之后的提交，跳过 `chore(release)`。
3. 按提交类型计算下一个版本号，可用 `patch`、`minor`、`major` 显式指定。
4. 生成变更日志段落，插入 `CHANGELOG.md` 顶部。
5. 写入四处版本号，更新 `uv.lock`。
6. 运行 `ruff`、`pytest` 与文档检查。
7. 提交为 `chore(release): v0.1.53`，打附注标签 `v0.1.53`。
8. 推送 `develop` 与标签，把 `main` 快进到发布提交并推送，最后切回 `develop`。

## 持续集成

- 推送与拉取请求：`CI` 检查工作区格式、测试、覆盖率、构建与文档，并用 `scripts/check_release.py` 校验版本一致。
- 标签推送：`Release` 先校验标签与版本号，再构建源码包与轮子，最后以 `CHANGELOG.md` 中该版本的段落作为发布说明创建 GitHub Release。
- 拉取请求标题：`Pull request` 工作流要求标题符合 Conventional Commits。

## 制品

- 源码包：`dist/*.tar.gz`。
- 轮子：`dist/*.whl`。
- 发布说明：`CHANGELOG.md` 中对应版本的段落。

## 撤回

已发布的版本不删除标签。发现严重缺陷时发布修订版本，并在 `CHANGELOG.md` 记录撤回原因。
