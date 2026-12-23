# Changelog

## 未发布

- 自有代码和文档改用 MITNC-1.0，依赖和历史授权保持不变。仓库清单按当前源码更新，已发布的 v1.0.0 归档保持不变。

## 1.0.0 - 2026-08-05

- 发布治理核对上游后，将 vendored `markdown-it-py` 由 4.0.0 升级至 4.2.0。
- 纳入上游对 `fragments_join` / `text_join` 二次复杂度的修复。
- 更新 parser 版本披露、SBOM、VENDORING 与 vendored 逐文件 hash。
- 不改变 v1.0 产品切线、issue schema、coverage schema 或语义层流转。
- 将通过作者侧闸门的 RC2 以仅元数据变更提升为稳定分发版。

## 1.0.0-rc1 - 2026-08-04

- 提炼并公开 Pass 0/1、M2 和候选级 M3 聚合能力。
- 冻结 issue、coverage、source authority、evaluation matching 和 accepted-only delivery 合同。
- 增加作者意图、修订来源、保护锚点和下游一致性检查合同。
- 明确语义价值证据尚未建立，语义层保持 candidate-only 和人工终裁。
- 排除特定书稿脚本、真实原文、私有 profile、真实 issue 集、人工基线、模型输出和绝对路径。
- 增加 MIT 许可、third-party notices、SBOM、vendoring 记录、公开 smoke test 和双平台安装验证流程。
