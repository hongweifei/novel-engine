# 发布流程

## 分支

| 分支 | 用途 |
|:--|:--|
| `main` | 已发布或待发布的稳定代码 |
| `develop` | 集成分支，功能合并后先进入这里 |
| `feat/*` | 功能分支，从 `develop` 切出 |
| `fix/*` | 修正分支，从 `develop` 切出 |
| `hotfix/*` | 紧急修正，从 `main` 切出，合并回 `main` 与 `develop` |

## 版本号

版本号遵循语义化版本：

- 破坏性变更升主版本。
- 新增能力升次版本。
- 修正与文档升修订版本。

发布前同时修改两处：

- `pyproject.toml` 的 `version`。
- `novel_engine/__init__.py` 的 `__version__`。

## 发布步骤

1. 在 `develop` 上确认 `uv run ruff check novel_engine tests` 与 `uv run pytest` 通过。
2. 更新 `CHANGELOG.md`，把改动归入新增、变更、修正、破坏性变更。
3. 修改版本号，提交：`chore: 发布 0.1.0`。
4. 把 `develop` 合并到 `main`。
5. 打标签并推送：

```bash
git tag -a v0.1.0 -m "发布 0.1.0"
git push origin main
git push origin v0.1.0
```

6. 持续集成在标签上构建源码包与轮子，并创建 GitHub Release。
7. 合并 `main` 回 `develop`，保持两边一致。

## 制品

- 源码包：`dist/*.tar.gz`。
- 轮子：`dist/*.whl`。
- 发布说明：由 `CHANGELOG.md` 生成。

## 撤回

已发布的版本不删除标签。发现严重缺陷时发布修订版本，并在 `CHANGELOG.md` 记录撤回原因。
