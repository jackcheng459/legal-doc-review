# VENDORING.md — vendored 依赖治理记录

| 字段 | markdown-it-py | mdurl |
|---|---|---|
| 上游仓库 | https://github.com/executablebooks/markdown-it-py | https://github.com/executablebooks/mdurl |
| 版本 | 4.2.0 | 0.1.2 |
| 分发物 | markdown_it_py-4.2.0-py3-none-any.whl (PyPI) | mdurl-0.1.2-py3-none-any.whl (PyPI) |
| SHA-256 | 9f7ebbcd14fe59494226453aed97c1070d83f8d24b6fc3a3bcf9a38092641c4a | 84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8 |
| 许可 | MIT（LICENSES/MIT-markdown_it.txt；含上游 JS markdown-it 的 MIT：LICENSES/MIT-markdown_it-upstream-js.txt） | MIT（LICENSES/MIT-mdurl.txt） |
| Requires-Python | >=3.10（项目最低 3.11+，满足） | >=3.7 |
| vendored 位置 | scripts/_vendor/markdown_it/ | scripts/_vendor/mdurl/ |
| 本地补丁 | 无（原样 vendored，禁止就地修改；需修改时走上游或 adapter 层） | 无 |
| 更新日期 | 2026-08-05 | 2026-07-30 |
| 安全更新流程 | 每次发版前核对上游 GitHub Releases 与安全公告；升级时重新记录版本+SHA-256，重跑全部 parser fixtures 后方可替换 | 同左 |

校验方式：`python3 tests/verify_vendor.py`（对 _vendor 逐文件哈希清单核验，清单在 SBOM.json）。

M0.6.3 说明：`tasklist` 由 `scripts/parser_adapter.py` 在 `list_item` 上做词法语义标注，
未启用 markdown-it-py 的同名规则，也未新增第三方依赖。运行时会在
`meta.extension_implementation` 中分别披露 `table=markdown-it-py` 与
`tasklist=parser_adapter`。

M5.1 发布治理说明：4.2.0 包含上游 PR #389 的二次复杂度修复。上游披露的
对抗样本为约 190 KB、单行约 3 万个词内下划线；修复前后解析行为不变。
