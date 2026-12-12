# ArtLIVE 画智体 · AI Services

本仓库维护导赏、智能评析和国画助手的模型执行。用户身份、任务、历史记录、媒体与公开 API 归 [Core](https://github.com/bailangguihun/auralink-core-api) 管理。内部服务通过回环地址和内部令牌接收请求。[Deploy](https://github.com/bailangguihun/auralink-deploy) 管理 R25 进程、配置与回退。

## 按功能定位

| 任务 | 代码与边界 | 主文档与离线验证 |
| --- | --- | --- |
| 国画助手 | [路由](critic-service/app/assistant/router.py)与[流式执行](critic-service/app/assistant/execution.py)挂在 Critic 进程内。查询既有聊天、核对发送结果走 [Core](https://github.com/bailangguihun/auralink-core-api/blob/main/docs/assistant-execution.md)，不要重新分派模型 | [助手私有协议](docs/assistant-runtime.md) · [流式、重复请求与取消](tests/test_assistant_contract.py) |
| 智能评析 | [服务入口](critic-service/app/main.py) → [九步编排](critic-service/app/orchestrator.py) → [结果结构](critic-service/app/schemas.py)。调整报告时核对 [Core 验收](https://github.com/bailangguihun/auralink-core-api/blob/main/src/main/java/com/auralink/critic/service/CriticResponseValidator.java) 与 [Web 解析](https://github.com/bailangguihun/auralink-web/blob/main/lib/painting-insight-contracts.ts) | [评析契约](critic-service/README.md) · [两套方案](tests/test_critic_contract.py) |
| 画作导赏 | [Flask 入口](guide_service/app.py) → [结构校验](guide_service/schema.py) | [导赏契约](guide_service/README.md) · [导赏测试](tests/test_guide_contract.py) |
| 源码打包与发布 | [候选清单](scripts/ai_release_candidate.py) · [发布工作流](.github/workflows/release-candidate.yml) | [发布条件](docs/r25-release.md) · [清单测试](tests/test_ai_release_candidate.py) |

Guide 和 Critic 的 R25 约定端口分别为 `19084`、`19085`。助手与评析共用后者，两者分别检查就绪状态。MusicGen、Vision、VMM 保留独立源码，均不包含在这个发布包中。VMM 单独受 [Deploy 生命周期管理](https://github.com/bailangguihun/auralink-deploy/blob/main/docs/vmm-managed-lifecycle.md)。具体服务是否运行及允许调用，需核验目标环境。

## Guide Service

Guide 接收 Core API 提供的结构化画作资料和知识条目，返回摘要、八个章节、亮点与知识引用。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/health` | 返回服务状态及 provider/model 配置状态 |
| `POST` | `/v1/guide/generate` | 生成导赏，要求 `X-Auralink-Internal-Token` |

注意：

- 健康检查 HTTP 200 只表示端点可响应，还需检查 `providerConfigured` 与 `modelConfigured`。
- 生成接口先鉴权，再校验输入或调用 provider。
- 返回内容必须通过结构校验，不接受任意模型文本冒充成功结果。
- R25 运行端口为 19084；源码开发默认端口为 5003。
- 绑定地址必须是 `127.0.0.1` 或 `::1`。

详见 [Guide Service 说明](guide_service/README.md)。

## Critic Service

Critic 使用四位专家独立观察、共享意见复议，再由主持人汇总。完整流程包含九个模型步骤，输出结构化意见而非分数。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/health` | 返回配置、视觉能力与降级状态 |
| `GET` | `/api/v1/readiness` | 检查评价可用性，要求内部 token |
| `GET` | `/api/v1/evaluation-profiles` | 获取评价方案 |
| `POST` | `/api/v1/evaluations` | 提交图片评价，要求 `X-Auralink-Critic-Token` |

支持 `authoritative_four` 与 `requested_four` 两种评价方案。默认执行策略为 `isolated-stub-only`；生产必须显式选择 `configured-provider`，并同时具备内部令牌、模型、密钥及视觉能力。

健康检查返回 200 不等于可执行评价。应检查 `status`，并使用受保护的 readiness 端点确认 `evaluation_available`。

详见 [Critic Service 说明](critic-service/README.md)。

## 本地开发

### 环境要求

- Python 3.10
- pip
- 独立虚拟环境
- 运行真实 provider 时所需的服务端凭据

### 安装与测试

用 Python 3.10 从新克隆开始。已有独立工作树时，直接在仓库根目录从创建虚拟环境开始。

```bash
git clone https://github.com/bailangguihun/auralink-ai-service.git
cd auralink-ai-service

python3.10 -m venv .venv
source .venv/bin/activate

python -m pip install -r guide_service/requirements.txt \
  -r critic-service/requirements.txt

python -m pytest -q tests
```

测试使用进程内 HTTP 客户端和确定性本地 provider：

- 不使用真实密钥
- 不访问模型 provider
- 不需要 GPU
- 隔离私有环境文件
- 阻止 Guide、Requests 与 HTTPX 的网络传输路径

也可分别运行契约测试：

```bash
python -m pytest -q tests/test_guide_contract.py
python -m pytest -q tests/test_critic_contract.py
python -m pytest -q tests/test_assistant_*.py
python -m pytest -q tests/test_ai_release_candidate.py
```

离线测试通过只证明接口、鉴权和数据契约符合预期，不代表真实模型连通性、生成质量或 GPU 推理已经验证。

## 本地启动

Guide：

```bash
python -B -m guide_service
```

Critic（从 `critic-service` 目录或配置相应的 Python 导入路径）：

```bash
python -B -m uvicorn app.main:app --host 127.0.0.1 --port 19085
```

R25 生产环境由托管包装器注入配置并管理进程，不要用本地开发命令替换生产启动器。

## 配置与安全

可提交的 [`.env.example`](.env.example) 只记录无密钥示例。助手的独立配置入口见[私有执行协议](docs/assistant-runtime.md)。以下为 Guide 与 Critic 的主要配置。

### Guide

- `QWEN_API_KEY`
- `QWEN_BASE_URL`
- `QWEN_MODEL`
- `AURALINK_GUIDE_INTERNAL_TOKEN`
- `AURALINK_ENV_FILE`

### Critic

- `LLM_PROVIDER`
- `LLM_API_KEY` 或 provider 对应密钥
- `LLM_BASE_URL`
- `LLM_MODEL`
- `AURALINK_CRITIC_INTERNAL_TOKEN`
- `AURALINK_CRITIC_EXECUTION_POLICY`

安全规则：

- 真实 `.env`、内部令牌与 provider 密钥不得提交到 Git。
- 服务必须仅监听回环地址，不直接暴露到公网。
- 内部鉴权必须先于图片处理、输入解析和 provider 客户端创建。
- 未知执行策略、配置缺失或能力不匹配时必须保持不可用。
- 不要在发布过程中原地重装生产虚拟环境依赖。

## 协作与发布

[贡献说明](CONTRIBUTING.md)列出开发与检查流程。普通 PR 的[源码检查](.github/workflows/ci.yml)只执行离线验证。向 `release` 推送或在该分支手动运行[发布工作流](.github/workflows/release-candidate.yml)可能触发生产发布，先核对[工作流条件和结果](docs/r25-release.md)与 [R25 运行边界](docs/r25-ai-services.md)。
