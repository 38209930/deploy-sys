# DDMP 测试发布

在 DeploySys 选择 DDMP 下的服务，再选择 `test`。

| 服务 | 发布 | 状态检查 |
| --- | --- | --- |
| DDMP API 发布 | 在 `172.27.182.61` 切换并重启 `ddmp-test-api.service` | 检查服务器状态和公网 `/healthz` |
| DDMP PC OSS | 发布管理端到北京 OSS 测试桶 `digital-defocusing-myopia-prevention-test`，并切换测试站点到同一份静态文件 | 比对测试桶和公网首页，检查首页引用的 JS、CSS |
| DDMP PC 服务器部署 | 将管理端发布到 `172.27.182.61` 的测试站点 | 检查测试站点的首页和静态资源 |

管理端通过 [DDMP 测试站点](https://ddmpapi-test.svision100.com/#/login) 访问，浏览器从同一域名的 `/api` 调用后端。OSS 发布参数由 `/Volumes/SSD/work/ddmp/prod/deploy/ddmp-ecs.md` 的 `OSS测试环境` 段提供。当前测试站点通过 ECS 提供静态文件。

首次登记菜单时，在 DeploySys 工作目录运行以下命令。每个目标也可在终端直接执行。

```bash
python3 scripts/configure-ddmp-test.py
python3 scripts/ddmp-test-deploy.py api deploy
python3 scripts/ddmp-test-deploy.py web deploy
python3 scripts/ddmp-test-deploy.py api status
python3 scripts/ddmp-test-deploy.py web status
```

在命令末尾追加 `--server-only` 可通过终端运行 PC 服务器测试目标。OSS 测试发布凭据需要测试桶的对象读写权限。首次上传时若 OSS 返回 `403 AccessDenied`，检查测试凭据对该桶的 `oss:PutObject` 授权。

脚本从固定的 Git 提交构建。初始版本是 API `1dd5e506`、管理端 `badebd8d`。验证其他版本与测试库兼容后，可在发布命令追加 `--commit <完整提交哈希>`。API 构建需要 JDK 8 与 Maven，管理端构建使用 x86_64 Node 14 和 `ddmp-pc` 已安装的依赖。

发布从服务器沿用 DDMP 测试运行配置。MySQL 和 MongoDB 使用 `ddmptest`，MongoDB 和 Redis 位于 `172.27.182.62`。API 就绪检查失败时恢复上一个版本，已有的版本目录保留在 `/opt/ddmp-test/releases/`。管理端先上传资源，再切换 OSS 首页与服务器静态文件。OSS 发布过程中被覆盖的内容保存在 DeploySys 的 `data/local-ddmp-test/`，供恢复使用。
