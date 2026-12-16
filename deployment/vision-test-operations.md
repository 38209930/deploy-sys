# 共享测试机 API 发布与重启

在 DeploySys 目录执行 `python3 scripts/vision-test-api.py --configure`。只登记下列三个服务的 test 目标。已有旧菜单按既知命令迁移，陌生命令会阻止覆盖。ConfigStore 负责版本校验、私有备份与保存。已打开的菜单需刷新。

| 产品 | 服务 ID | B 接流实例 | A+ 兼容实例 | 不能由该入口重启的服务 |
| --- | --- | --- | --- | --- |
| DDMP | flow-ddmp-api-release | ddmp-test-api 18090 | ddmp-test-passive 18094 | 网关、A+ |
| ETBST | flow-etbst-api-release | etbst-test-b 18093 | etbst-test-a 18092 | Redis、网关、A+ 调度 |
| M1-X | m1x-api-test | m1x-test-catalog-b 18082 | m1x-test-catalog-aplus 18081 | 原 API 18080 及其 18445 回调、Worker、A+ |

三个操作分别可通过菜单或下列命令执行。产品名可替换为 DDMP 或 ETBST。

```sh
python3 scripts/vision-test-api.py M1-X status
python3 scripts/vision-test-api.py M1-X deploy
python3 scripts/vision-test-api.py M1-X restart
```

- 状态检查会比对平台审核回执、在机 JAR、运行进程、端口、调度、网关或 ALB 指向、公网健康和未登录请求的拒绝状态。
- 发布将测试流量切至已在机且校验通过的 B。相同版本已接流时不重启。新构件须先按平台仓发布手册构建、审核并预置，更新回执和开机恢复脚本。本命令不构建当前业务分支，不接受任意提交或 JAR。
- 重启要求 B 正常接流、A+ 就绪。切到 A+，复核公网并等待在途连接排空，再重启 B。B 启动失败时保持 A+。DDMP 的 B 同时拥有调度和 18444 训练回调，重启该进程会短时影响这些功能，需安排无训练写入的窗口。M1-X 使用临时精确健康路径和专用请求头预检，不允许 18080 接流。
- 任何结果不明时先查状态、服务日志及实际接流组。不要重发写命令。仅 B 异常而 A+ 正常时保留 A+，按平台仓手册单独修复 B，核实两版就绪后再发布。禁止并行使用其他机器、云控制台或早期发布工具切换同一产品。
- 依赖本机 `/Volumes/SSD/work/ddmp/prod/stopmp/vision-platform/verification/vision_test_ops.py`、原测试 SSH 连接、系统 CA。M1-X 另需已有的北京 ALB CLI 授权。缺少依赖时停止。私有配置、凭据和日志不得提交。
