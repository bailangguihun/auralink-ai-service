# AI 服务开发入口

使用 ArtLIVE 多仓工作区时，若工作区文件旁有 `PROJECT_MAP.md`，先核对任务目录和版本。先用[功能索引](README.md#按功能定位)定位服务。[助手](docs/assistant-runtime.md)与[智能评析](critic-service/README.md)共用进程，分别核对配置、就绪与协议。

- 优先按[离线测试说明](README.md#安装与测试)验证。区分模拟回复、进程就绪和真实提供商验收，真实调用需已有授权。
- 改响应时检查 Core 接收与 Web 展示。新增运行文件时按[发布说明](docs/r25-release.md)核对打包和接收两侧清单，协作流程见 [CONTRIBUTING](CONTRIBUTING.md)。
- 交付前对照 [PR 模板](.github/pull_request_template.md#独立审查)记录独立审查与复测。请未参与实现的审查者或新会话从用户要求和实际差异复核。评析变更核对[三仓样本](critic-service/README.md#三仓评析样本)、调用次数和错误分类。
