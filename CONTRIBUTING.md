# 协作与发布

先检查 `git status --short --branch` 和 `git worktree list`，保留其他任务的分支与工作区。日常开发从核验过的远端 `main` 创建功能分支，提交 PR 到 [本仓库](https://github.com/bailangguihun/auralink-ai-service) 的 `main`。按[模板](.github/pull_request_template.md)记录行为、关联仓库及验证结果，合并前核验实际权限与分支规则。按项目约定，仅 `bailangguihun` 通过 PR 合入 `main` 和 `release`。`main` 用于集成变更，`release` 用于记录已批准发布的版本。

发布时从**本仓库的 `main` 向 `release`** 创建 PR。禁止把功能分支或 fork 的同名 `main` 直接合入 `release`。`AI Service CI` 会验证分支名和来源仓库。`AI source checks` 继续作为既有必需检查，包含源码编译与 Guide、Critic、Assistant 和候选清单测试。`release` 还需 `Verify main-to-release promotion`。

## 检查范围

[源码检查工作流](.github/workflows/ci.yml)使用 Python 3.10，运行命令见 [README](README.md#安装与测试)。`AI source checks` 编译 Guide、Critic、三个旧服务和测试目录的第一方 Python，要求当前服务的模块、依赖文件及旧服务关键入口存在。该步骤不导入服务，也不编译 `vmm-service/third_party` 中的 AudioCraft 快照。

同一个 `AI source checks` job 随后安装两个轻量服务的声明依赖，通过进程内客户端验证配置、鉴权、健康/就绪、请求结构及确定性本地评价流程。测试隔离私有环境配置并阻止 provider 网络传输，不使用真实密钥或 GPU。

语法和离线契约检查不能证明真实 provider 的连通性与生成质量，也不能证明旧 GPU 服务可加载或推理正确。涉及这些内容的 PR 应记录相应环境、执行命令、结果及未完成事项。不要为了通过 CI 在生产环境原地重装依赖或整套 GPU 环境。

## 资源与密钥

模型权重、模型缓存、运行数据库、生成音频、真实环境文件和密钥不进入 Git。使用可提交的示例配置记录所需变量，实际值由服务器配置提供。更新模型或 GPU 依赖前，核对当前运行环境、磁盘空间和恢复方式。

## 发布影响

修改服务模块、依赖或打包路径时，同步对照[候选创建器](scripts/ai_release_candidate.py)与 [Deploy 接收器](https://github.com/bailangguihun/auralink-deploy/blob/main/r25/ai_release_candidate.py)，运行 `python -m pytest -q tests/test_ai_release_candidate.py`。修改私有协议或响应时，在 PR 中列出对应 Core/Web 版本、兼容顺序、未验收项和回退依据。

`release` 工作流包含有条件的生产发布步骤。按[发布说明](docs/r25-release.md)分别记录源代码版本、候选身份、控制器结果和实际服务验收。
