# deploy-sys

`deploy-sys` 是一个轻量部署运维工具，用来把多个项目、多个子任务服务的常用命令集中保存，并通过终端菜单或本地浏览器客户端执行。

它不接管 CI/CD，不维护服务器配置，也不要求你把部署流程拆成固定字段。你输入原始命令，工具负责保存、展示、执行和记录日志。

日常启动、菜单操作和常见问题见 [简明使用说明](QUICKSTART.md)。

## Features

- 项目、子任务、执行目标三层管理：`project -> service -> target`
- 每个执行目标保存一组原始命令，支持粘贴多行命令
- 执行目标名称可自定义，例如 `默认`、`test`、`prod`、`local`
- 多行命令在同一个 shell 会话运行，`cd`、`export` 等上下文会保留到下一行
- 状态检查命令按执行目标单独保存，可直接粘贴多行命令
- 本地浏览器客户端支持点击项目、服务、执行目标后直接执行
- 本地浏览器客户端支持直接编辑命令预览并保存
- 本地浏览器客户端新增服务时可一次填写服务 ID、执行目标和执行命令
- 本地浏览器客户端新增执行目标时可一次填写目标名称和执行命令
- 本地浏览器客户端只监听 `127.0.0.1`，避免 Tk 原生控件在 macOS 上卡死
- 命令编辑后必须保存才可执行，切换或刷新会提示未保存内容
- 全局同一时间只执行一个任务，可在页面内取消
- 本地浏览器客户端日志采用分块刷新并限制页面保留量，避免长输出导致界面卡顿
- 执行日志本地保存，并对疑似敏感值做脱敏
- 可查看项目完整配置和配置文件路径，并可编辑或删除项目、服务、执行目标
- 保存采用原子写入、版本冲突保护和本地备份，避免多窗口覆盖配置

## Install

建议使用 Python 3.10+。

```bash
pip install -r requirements.txt
```

## Usage

终端版：

```bash
python3 deploysys.py
```

本地浏览器客户端：

```bash
python3 deploysys_gui.py
```

mac 也可以直接双击，启动后会自动打开浏览器：

```text
deploysys_gui.command
```

Windows 可以双击：

```text
deploysys_gui.cmd
```

首次启动会自动生成：

- `config/projects.yaml`
- `config/settings.yaml`
- `.gitignore`
- `logs/`
- `data/`

首次保存项目后生成 `config/projects.local.yaml`；真实项目配置始终写入该私有文件。

售后工单项目的测试 `dev`、生产 `release` 分支选择及发布后 `master` 收口见 [售后工单部署分支说明](deployment/service-order-branch-workflow.md)。菜单设置使用项目专用脚本，保留既有阿里云 Flow 和静态发布入口。

首页菜单：

```text
1. 选择项目
2. 新增项目
0. 退出
```

选择项目后进入当前项目菜单：

```text
1. 执行服务命令
2. 服务状态检查
3. 新增服务
4. 查看项目配置
5. 删除已录入内容
0. 返回项目列表
```

终端导航按 `首页 -> 项目列表 -> 当前项目菜单 -> 服务 -> 执行目标 -> 操作` 逐级进入；所有编号菜单都可以输入 `0` 返回上一级。执行命令或状态检查结束后，会回到当前项目菜单，不会跳回首页。新增服务、删除服务或删除命令后仍停留在当前项目；删除整个项目后返回项目列表。

表单和多行命令录入中，输入 `:back` 可取消当前录入。命令输入仍以空行结束，部署命令按录入顺序保存在同一命令块里执行。

## Data Model

录入模型保持简单：

- 项目：例如 `demo-platform`
- 子任务服务：例如 `front-api`、`back-api`、`web-admin`
- 执行目标：例如 `默认`、`test`、`prod`，名称可自定义
- 命令：每个执行目标保存一组多行原始命令，并在同一个 shell 中按顺序执行

系统不会要求你输入 `local/ssh`、`host`、`workdir`、端口、Health URL、密钥名，也不会要求你把命令拆成 `build/deploy/start/stop`。命令怎么执行，由你粘贴的原始命令决定。

本地浏览器客户端里：

- 点“新增服务”时，可以一次填写服务 ID、服务名称、执行目标和执行命令。
- 选中某个服务后点“新增执行目标”时，可以一次填写执行目标和执行命令。
- 状态检查使用独立页签；首次录入可直接粘贴多行，不会弹出单行输入框。
- 命令输入框支持直接粘贴多行命令，保存后会自动重新加载并保留选中项。

## Example Config

`config/projects.yaml` 示例：

```yaml
schema_version: 2
revision: 1
projects:
  - id: demo-platform
    name: Demo Platform
    type: other
    platform: mac
    services:
      - id: front-api
        name: Front API
        type: dotnet
        targets:
          test:
            shell: auto
            commands:
              run:
                - cd /path/to/demo/front-api
                - ENV_FILE=config/env.test.example bash scripts/deploy-front-api.sh
          prod:
            commands:
              run:
                - cd /path/to/demo/front-api
                - ENV_FILE=config/env.prod.example bash scripts/deploy-front-api.sh
            status_commands:
              - cd /path/to/demo/front-api
              - bash scripts/check-front-api.sh
```

命令录入示例。部署成功后的本地清理由最后一行明确命令完成；工具不会根据输出自动删除目录：

```text
命令[1]: cd /path/to/demo/front-api
命令[2]: ENV_FILE=config/env.prod.example bash scripts/deploy-front-api.sh
命令[3]: your-existing-cleanup-command
```

浏览器客户端可以一次粘贴完整命令块。终端兼容入口可逐行粘贴或一次粘贴多行，仍以空行结束录入。

## Safety Notes

- `config/projects.yaml` 是公开模板，默认保持 `projects: []`。
- 本机真实项目配置写入 `config/projects.local.yaml`，该文件默认不会提交到 Git。
- `config/secrets*`、`logs/`、`data/operation_logs.jsonl`、`data/config-backups/` 默认不会提交到 Git。
- 配置损坏时会保留原文件并尝试恢复最近一次有效备份；版本冲突不会静默覆盖另一个窗口的数据。
- 不要把真实密码、Token、证书、私钥写进公开配置或 README。
- 如果命令里必须使用密钥，建议从本机环境变量、私有配置文件或部署脚本内部读取。
- 公开仓库只应保留示例路径，例如 `/path/to/demo/app`。

## Test

```bash
python3 -m unittest discover -s tests
python3 -m py_compile deploysys.py deploysys_gui.py tests/test_deploysys.py
```

## M1X API / Worker 分离版发布

DDMP、ETBST 和 M1-X 的测试 API 使用[双实例发布和重启](deployment/vision-test-operations.md)。[M1X 测试部署](deployment/m1x-test-deployment.md)另列 OSS 入口。生产 API/Worker 入口保持原样。

`scripts/deploy-m1x-api-systemd.sh` 用于发布 API/Worker 分离后的 M1X API。脚本只操作 `m1x-api.service`，不会启动、停止或重启 Worker；Worker 状态只作为验收信息输出。

生产菜单在执行源码推送、构建或部署前，会自动准备 `release`。终端菜单用逗号分隔编号多选分支，网页菜单用复选框选择；可以不选分支继续，也可以取消部署。候选分支按“存在 release 尚未包含的提交”判断，不依据提交日期；相同提交的本地和远端分支合并展示，已分叉的分支会标明。继续后同步并推送 release，只合入用户明确选择的分支。

构建命令成功后将仓库与源码提交写入本地 `data/build-success.json`；候选项标注该提交的成功记录，也可读取当前服务已有的 Flow 构建证据。分支有新提交后旧记录不再算当前版本构建成功。历史人工构建、未被菜单记录的构建会显示“当前提交未记录构建成功”，仍可由用户选择；这些状态不等同于业务验收通过。

未提交业务改动、分支分叉、合并冲突或等待选择期间的分支更新会停止部署，不自动 stash/reset 或覆盖文件。允许已跟踪环境文件的未暂存本地差异，Git 切换本身仍会阻止覆盖。release 被其他 worktree 占用时使用该工作区，并将源码命令路径切换过去。工具自身的仓库不会被当作业务源码仓库。测试菜单继续使用原 dev 流程；状态、日志、启停命令不进入合并提示。

ACS 服务统一选择“发布”：确认分支选择后，自动推送 release、构建镜像、核对源码与 digest、通过上线卡点、更新 ACS 并检查 rollout。镜像 `source_commit` 必须与当前 release 完全一致；提交变化后自动重新构建。同一提交的构建超时可继续跟踪，待上线镜像可复用；上线失败后再次执行会继续验收，不能仅凭镜像已相同判定成功。本功能只在用户执行菜单时运行。

父目录包装脚本可用目标级 `release_repos` 明确登记源码仓库，`release_required: true` 明确启用发布前分支选择。生产部署找不到源码仓库时停止并提示配置问题；状态、日志、重启、回滚和健康检查不触发分支合并。全量菜单排查结果见 [2026-10-09 排查记录](deployment/flow/menu-audit-2026-10-09.md)。

下面是直接调用旧 Java 脚本的源码选择规则；通过生产菜单执行时，前置步骤已经准备好 release。

所有由 deploySys 自管的 Java 源码发布统一使用 `scripts/git-release-source.sh` 选择构建版本。发布前会拉取当前分支和 `release`：若一方是另一方的祖先，则选择后代提交；提交相同则直接使用；两条分支已经分叉时停止发布。当前分支必须与对应远端分支一致，工作区必须干净。选中的提交会导出到 `/tmp` 隔离目录构建，发布过程不会切换或修改开发工作区分支。该规则适用于 M1X API/Worker、STOP、ETBST、DDMP、VET、DGYE 及 DDMP-family 通用发布脚本。

发布流程包含以下门禁：

- 本地工作树必须干净，当前分支必须与指定远端分支一致；可用 `M1X_EXPECTED_COMMIT` 锁定批准部署的 commit。
- 使用 JDK 8 执行 `mvn clean verify`，测试成功后才上传 API Jar。
- 使用已固化的 SSH 主机指纹连接，不接受未知或变化后的主机密钥。
- 上传后校验 SHA-256，备份当前 Jar，再通过 systemd 替换并启动。
- 验收 `/actuator/health`、8080 端口归属、运行 Jar 哈希和 API 日志无调度标记。
- 验收失败时停止新 API、恢复旧 Jar 并启动旧 API，然后以失败状态退出；不会自动重复发布。

deploySys 本机私有配置中保留两个独立入口：`M1X -> m1x-api-new -> prod` 只构建、发布和检查 API；`M1X -> m1x-worker-new -> prod` 只构建、发布、重启和检查 Worker。Worker 发布采用单实例停机替换，验收失败时恢复上一版 Jar。

`scripts/deploy-stop-api-systemd.sh` 用于向新 ECS 发布未拆分 Worker 的 STOP API，固定检查 `stop-api.service` 与 8070 端口。发布时先备份当前 Jar，再停服替换并启动；HTTP 或哈希验收失败会恢复上一版。由于定时任务仍在 API 内，切换服务器前必须确保旧实例已停止，禁止新旧实例重叠运行。

`scripts/deploy-etbst-api-systemd.sh` 复用相同的安全发布流程，发布 ETBST 的 `etbst-api.service` 并检查 8060 端口。ETBST 同样尚未拆分定时任务，旧实例必须在新实例启动前退出。

`scripts/deploy-ddmp-api-systemd.sh` 发布 DDMP 的 `ddmp-api.service` 并检查 8050 端口。DDMP 尚未拆分定时任务，切换时同样禁止新旧实例重叠运行。

`scripts/deploy-vet-api-systemd.sh` 发布 VET 的 `vet-api.service` 并检查 8040 端口。VET 包含高频定时任务，发布前必须确认旧实例已经退出。

`scripts/deploy-dgye-api-systemd.sh` 发布 DGYE 的 `dgye-api.service` 并检查 8030 端口。DGYE 尚未拆分定时任务，切换时禁止新旧实例重叠运行。

## 云效 Flow 发布命令（ACS/ACR 生产）

生产 api/worker 服务已迁入北京 ACS（镜像在 ACR `ruishi-java-prod` / `ruishi-dotnet-prod`），上述 `scripts/deploy-*-systemd.sh` 的 SSH+systemd 流程仅保留用于开发测试。生产发布改为本地触发云效 Flow 流水线：Codeup `release` 分支 → 构建镜像 push ACR → 人工确认卡点 → 固定 digest 更新 ACS Deployment。**流水线手动触发，push 不自动构建。**

命令入口 `scripts/flow-release.sh`（子命令 `release | push | build | deploy | status | apply`），通过阿里云 CLI 调用云效 OpenAPI，显式 `--profile ruishi-prod-acr --region cn-beijing` 并核验账号。ACS 服务在 deploySys 中只有一个“发布”入口；同一服务的“状态检查”读取构建、确认两条 Flow 流水线及 ACS Deployment/Pod 运行态。`release` 要求显式 `FLOW_CONFIRM=yes`，菜单已配置该参数，执行前显示生产发布说明。认证失效执行 `aliyun configure --profile ruishi-prod-acr`。

详细说明、现网核实结论与待办的控制台授权清单见 [deployment/flow-release-commands.md](deployment/flow-release-commands.md)；流水线 YAML 模板见 [deployment/flow/pipeline-etbst-api.yaml](deployment/flow/pipeline-etbst-api.yaml)。

## ACS 当前资源占用查询

每个 ACS 服务的“状态检查”会包含容器 CPU/内存近期用量、requests/limits、Pod IP、Ready、重启及上次退出原因。命令也可独立执行：

```bash
python3 scripts/acs-resource-usage.py --namespace points-mall --deployment points-mall-front
```

使用指定生产 Profile，经阿里云 API 获取临时 ACS 访问配置，自动清理；需要 OpenVPN 可达集群私有 API 及 metrics-server。查询只读，不启动业务、不修改资源。零副本显示无 Pod；指标不可用会提示并返回非零，不能解释为零用量。该命令不提供历史峰值或 CPU 限流统计。`python3 scripts/sync-flow-menus.py` 可同步各服务的本机菜单。
