# AI 服务的 release 发布

[源码检查](../.github/workflows/ci.yml)用于开发分支的 PR 和 `main` 集成。[发布工作流](../.github/workflows/release-candidate.yml)由推送 `release` 或手动运行触发。手动运行也必须通过来源检查，仅接受 `bailangguihun/auralink-ai-service` 的 `refs/heads/release`。晋级路径见[协作说明](../CONTRIBUTING.md)。

## 先确认工作流走到了哪一步

| 阶段 | 行为与可核验证据 |
| --- | --- |
| `candidate` | 运行离线测试、生成并验证 `ai-release-candidate.json` 和 `ai-source.zip`。核对提交、Actions run ID、attempt 和摘要。产物不携带服务器控制器。 |
| `deployment-disabled` | 仓库变量 `R25_DEPLOY_ENABLED` 不等于字符串 `true` 时记录 `NOT_DEPLOYED`，不连接服务器。 |
| `publish` | 开关为 `true` 时进入 `production` 环境，受该环境当次规则约束。核对发布头、传输候选并调用预装的 R25 控制器。等待审批或传输结束都不能证实切换。 |
| 控制器与验收 | `AI_IDENTICAL_SOURCE_REGISTERED` 表示源码相同、登记来源，`AI_SOURCE_PUBLISHED` 表示已切换源码。核对事务、当前版本及[服务就绪](r25-ai-services.md)，单列尚未执行的真实模型验收。 |

开关值、审批和安装状态随环境变化，以对应运行及控制器记录为准。失败或中断时保留原始失败和事务记录，按 [Deploy 发布契约](https://github.com/bailangguihun/auralink-deploy/blob/main/r25/AI_RELEASE_CONTRACT.md)核验恢复状态。涉及助手与 Critic 协同变更时，还需核对[后继发布的兼容条件](https://github.com/bailangguihun/auralink-deploy/blob/main/docs/assistant-illustration-core-successor.md)。

## 候选文件与兼容范围

[创建器](../scripts/ai_release_candidate.py)的 CLI 默认生成 V2，覆盖 Guide、Critic 和 Assistant。V1 是早期 19 文件基线，V2 增加 8 个 Assistant 模块。版本、仓库身份与完整清单由创建器和 [Deploy 接收器](https://github.com/bailangguihun/auralink-deploy/blob/main/r25/ai_release_candidate.py)分别验证，目标主机的策略还必须允许该版本。旧音乐服务、环境文件、模型、媒体和缓存不进入候选。

创建器要求 checkout 的 HEAD 和所选文件的 Git blob 与指定提交一致。新增运行模块要同步审核两端清单。依赖变更需单独评估候选环境和回退方式，不在现有生产环境内直接安装依赖。

在仓库根目录用 `python -m pytest -q tests/test_ai_release_candidate.py` 离线验证清单、身份和拒绝路径。发布身份由正式工作流提供，不为本地测试编造可发布的运行记录。
