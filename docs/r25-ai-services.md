# R25 AI 服务发布边界

AI 仓库维护服务源码、依赖声明和离线测试。Deploy 负责进程控制、私有配置注入、跨组件切换和回退。发布记录需列出相关仓库的实际提交。工作流、清单版本和条件发布见[发布说明](r25-release.md)。

## 发布必须核验的事实

| 服务 | 入口 | 绑定 | 配置就绪检查 |
| --- | --- | --- | --- |
| Guide | `python -B -m guide_service` | 回环 19084 | `/health` 的 `providerConfigured`、`modelConfigured`，内部令牌配置和进程身份 |
| Critic | `python -B -m uvicorn app.main:app` | 回环 19085 | 认证的 `/api/v1/readiness`：`evaluation_available: true`、`execution_policy: configured-provider` |
| Assistant | [挂载于 Critic](../critic-service/app/assistant/router.py) | 共用回环 19085 | 单独认证的 `/internal/v1/assistant/readiness` 与 `/internal/v1/assistant/models`，核对状态、配置摘要和模型能力 |

上述服务的 HTTP 200 都不足以确认真实 provider 请求可完成。生产验证应分开记录进程与配置检查、Core 到服务的内部契约检查，以及经授权的实际 provider 验证结果。读取就绪接口本身不消耗模型调用。

R25 现有 lifecycle 对 Critic main/config/llm 及环境包装器存在摘要绑定。生产发布不能直接覆盖代码再重启，而需在同一个受控操作中核验来源、保存完整旧版本与绑定、安装候选源码和对应绑定、确认进程加载新版本，并在失败时恢复旧状态。共享锁与版本记录必须覆盖 Core、AI 和 Deploy 之间的关系。

保持生产环境依赖与审核版本一致。升级前在独立候选环境验证并准备回退。

## 历史基线

早期源码迁入时，Guide 的 8 个 Python 文件与 requirements.txt、Critic 的 9 个 Python 文件与 requirements.txt 共 19 个文件，与独立采集的 SHA-256 一致。当时的记录只说明源码恢复。现行候选范围见[清单定义](../scripts/ai_release_candidate.py)。
