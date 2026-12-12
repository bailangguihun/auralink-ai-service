# Critic Service

Critic 是 Core 调用的 FastAPI 国画评价服务。四位专家分别观察，再共享意见复议，最后由主持人汇总；一次完整流程包含九个模型步骤，返回结构化意见，不打分。

支持 `authoritative_four` 和 `requested_four` 两种方案。`GET /api/v1/evaluation-profiles` 返回具体维度；`POST /api/v1/evaluations` 接收 `image`、可选 `profile`、`title` 和 `context`。评价接口要求 `X-Auralink-Critic-Token`，鉴权先于图片处理和模型客户端创建。

## 报告与请求边界

[应用入口](app/main.py)同时挂载[助手私有路由](app/assistant/router.py)。下文的就绪、策略和九步流程仅适用于智能评析。聊天和摘要见[助手协议](../docs/assistant-runtime.md)。

两种方案都要求最终报告的 `report.dimension_assessments[].conclusion` 含有效文本。空字符串、全部由 Python `str.isspace()` 所识别的空白字符或 BOM（`U+FEFF`）组成的结论均无效。有效结论保留原文。专家中间结果、列表中的空白条目沿用原有规则。

主持人汇总完成后，[编排层](app/orchestrator.py)在返回报告前检查结论。这一步放在[模型结构化输出重试](app/llm.py)之外，避免因结论空白而增加模型调用。[结构声明](app/schemas.py)仍负责类型校验。

仅当最终结论为空白时，评价接口返回 HTTP 502 并带 `X-Auralink-Critic-Error: INVALID_RESPONSE`。配套的 [Core 客户端](https://github.com/bailangguihun/auralink-core-api/blob/main/src/main/java/com/auralink/critic/provider/PythonCriticProvider.java)据此保留原来的无效结果分类。升级先更新 Core，再更新 AI。旧版 Core 会将该 502 归为服务不可用。旧版 AI 若返回 HTTP 200，[Core 验收](https://github.com/bailangguihun/auralink-core-api/blob/main/src/main/java/com/auralink/critic/service/CriticResponseValidator.java)和 Web 解析仍各自校验最终报告。

## 三仓评析样本

AI 仓库维护 [critic-report-v1.json](../tests/fixtures/critic-report-v1.json)。每种方案各含正常报告、列表中含空白项、结论为空白三种输入，前两种应通过，后一种应拒绝。[离线测试](../tests/test_critic_contract.py)模拟 SDK 回复，经过真实的九步编排和 HTTP 处理，检查实际调用次数、结果和错误分类。

在 AI 仓库根目录激活[测试环境](../README.md#安装与测试)，准备 Node.js 22.7 或更高的 22.x、JDK 17 和已缓存 Core 测试依赖的 Maven。将下面两个参数替换为本地可信的 Core 和 Web 仓库根目录。

```bash
python scripts/check_critic_contract.py --core ../core --web ../web
```

[检查脚本](../scripts/check_critic_contract.py)先比对三份样本与 v1 固定的 SHA-256，任一文件缺失或不一致即停止。随后运行 Web 解析测试、AI 模拟 SDK 测试和 [Core 与 AI 的本机 HTTP 联测](../tests/critic_http.py)。

1. 联测在临时目录用 `mvn -o` 编译 Core。先用 `CriticResponseValidator.canonicalize` 直接检查六份旧版响应，确保两份结论空白的报告也会被 Core 拒绝。
2. Core 使用实际的 `CriticClientConfiguration` 通过 `127.0.0.1` 随机端口提交合成图片。检查四份报告及其 `profile`、`model`、`rounds`、`partial`、`scoring_used` 的值和类型，并核对两次 HTTP 502 的错误标记及分类。预期共 6 次 HTTP 评价请求、54 个本地模拟步骤、0 次外部模型调用。
3. 脚本核对 Surefire 报告。Core 校验器、客户端、HTTP 联测分别至少有 9、4、1 项通过，缺失、重名、跳过或失败都将中止检查。随后把 Core 从 HTTP 响应生成的四份有效 JSON 交给 Web 的 `parsePaintingCritiqueTask`，与直接解析样本的结果比较。该步骤使用测试任务外层数据，不启动数据库或浏览器。

各仓日常测试只读本地副本。更新样本时同步版本号和文件名，并更新 Web 和 Core 的 `.github/workflows/ci.yml` 以及 AI 脚本中的校验值。将同一份文件复制到 Core 的 `src/test/resources/` 和 Web 的 `tests/fixtures/`，再运行上面的三仓检查。

## 健康与就绪

`GET /health` 返回 `status`、版本、provider/model 标识、`model_configured`、`vision_capable` 和 `detail`。配置不完整或策略阻止执行时，HTTP 状态仍为 200，但 `status` 为 `degraded`，不可将 200 当作可评价。

`GET /api/v1/readiness` 同样要求内部令牌，返回 `evaluation_available`、`reason`、provider/model 标识和 `execution_policy`。它只检查配置与策略，不上传图片、不创建评价任务、不请求 provider。

- `isolated-stub-only` 为默认策略，仅允许本地确定性 `stub`。
- `configured-provider` 为显式生产策略，还需密钥、模型、内部令牌和视觉支持都具备，才会报告 `evaluation_available: true`。
- 未知策略、被策略禁止或配置缺失均关闭可用性。源码中的 `deepseek` 分支当前标记为非视觉能力；这是现有代码行为，不是外部模型能力的长期保证。

## 配置和运行

服务读取进程环境；开发时 `python-dotenv` 可加载 `.env`。R25 由托管的环境包装器提供私有配置，并以 `python -B -m uvicorn app.main:app --host 127.0.0.1 --port 19085` 启动，Python 导入路径指向本目录。

主要配置项为 `LLM_PROVIDER`、`LLM_API_KEY`（或 provider 对应的环境变量）、`LLM_BASE_URL`、`LLM_MODEL`、`AURALINK_CRITIC_INTERNAL_TOKEN` 与 `AURALINK_CRITIC_EXECUTION_POLICY`。这些值由运行环境管理，不写入源码、测试夹具或 Actions 产物。新增 provider 需另行验证图片输入和结构化输出契约。

在仓库根目录执行 `python -m pytest -q tests/test_critic_contract.py` 可验证鉴权、策略、图片错误和两种方案的九步离线流程。测试输出明确属于确定性 stub，不代表实际模型的艺术评价质量或生产网络验证。

发布与回滚由 Deploy 的 R25 控制负责，详见 [R25 发布边界](../docs/r25-ai-services.md)。
