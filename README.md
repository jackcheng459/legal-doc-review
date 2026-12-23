# legal-doc-review

`legal-doc-review` 是一个 local-first 的法律文稿审校辅助 Skill。它对 UTF-8 Markdown 文稿执行确定性机械检查、覆盖率披露和审校数据底座准备，并可对外部模型生成的三个独立语义结果进行候选级聚合。

当前稳定分发版本为 `v1.0.0`。

版本口径：`v1.0.0` 是公开分发版本。运行产物中既有的 `skill_version`
字段保留各冻结流水线合同版本（例如 M1 `1.1.2`、M2 `2.2.0`），以兼容已冻结
schema，不表示公开包版本。

本版在发布治理中将 vendored `markdown-it-py` 由 4.0.0 升级到 4.2.0，
包含上游对长连续 token 合并的二次复杂度修复。该升级不扩展 v1.0 能力边界。

## 能力边界

- 机械层可运行：输入冻结、结构、本地链接与锚点、表格形状、有限排版、外部 URL 发现、四通道 issue 和 coverage。
- 数据层可运行：canonical source units、双台账、冲突候选、source-of-truth 五层、未激活术语与词表草稿、evaluation matching。
- 语义层只生成待人工裁决的 `warning`、`candidate` 或 `style`，不得进入 `error`，价值优势尚未建立。
- 不提供法律意见、合同实质审查、诉讼策略、法条效力判断、案件事实认定、自动改稿或 DOCX 修订模式。
- 默认脚本不联网、不调用模型、不覆盖原稿。

完整口径见 `skills/legal-doc-review/references/v1.0-capability-and-limitations.md`。

## 安装

将 `skills/legal-doc-review` 整个目录复制到客户端的用户 Skill 目录：

- Codex：`~/.codex/skills/legal-doc-review`
- Claude Code：`~/.claude/skills/legal-doc-review`

重新启动客户端或开启新会话后，使用 `$legal-doc-review` 或客户端支持的同名 Skill 调用方式。

## 快速验证

```bash
cd skills/legal-doc-review
python3 scripts/mechanical_pipeline.py \
  --input assets/manuscript.example.md \
  --output /tmp/legal-doc-review-smoke \
  --parser-config assets/parser-config.example.json \
  --profile assets/mechanical-profile.example.json \
  --root assets
```

仓库级 smoke test：

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

Agent Skills 规范验证：

```bash
skills-ref validate skills/legal-doc-review
```

## 安全与隐私

真实文稿、案件材料、私有 profile、source-of-truth、人工裁决和模型原始输出均应存放在 Skill 目录之外。向外部模型发送任何文本前，应按任务单独确认数据边界和授权。

## License

本仓库中程建都有权许可的原创部分自本次许可变更起采用 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)。第三方材料保留原有许可和署名，已授出的旧版许可不受影响。 未另行授权的贡献保留[原 MIT 许可及署名](https://github.com/jackcheng459/legal-doc-review/blob/ce5d494a78d94c57cfbe1efff5d54db7460d5ec0/LICENSE)。vendored 依赖的版本、哈希与许可见 `skills/legal-doc-review/SBOM.json`、`VENDORING.md`、`THIRD_PARTY_NOTICES.md` 和 `LICENSES/`。

## Authors and repository

- Attribution: Jack Cheng（程建都）及 legal-doc-review contributors
- Repository: <https://github.com/jackcheng459/legal-doc-review>
