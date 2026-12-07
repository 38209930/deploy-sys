# DDMP 测试发布

在 DeploySys 选择 DDMP 下的服务，再选择 `test`。

| 服务 | 发布 | 状态检查 |
| --- | --- | --- |
| DDMP API 发布 | 在 `172.27.182.61` 切换并重启 `ddmp-test-api.service` | 检查服务器状态和公网 `/healthz` |
| DDMP PC OSS | 发布管理端到北京 OSS 测试桶 `digital-defocusing-myopia-prevention-test` | 核对 OSS 域名的首页、JS、CSS 和 API 跨域预检 |
| DDMP PC 服务器部署 | 将管理端发布到 `172.27.182.61:8090` 的内网备用站点 | 检查服务器静态首页 |

公网管理端由 OSS 提供，使用 `https://ddmpapi-test.svision100.com/api` 调用后端。API 域名的根路径跳转到 OSS 管理端。`172.27.182.61:8090` 的 DDMP Nginx 允许 `https://ddmp-test.svision100.com` 跨域访问 API。OSS 发布参数由 `/Volumes/SSD/work/ddmp/prod/deploy/ddmp-ecs.md` 的 `OSS测试环境` 段提供。[DDMP 测试管理端](https://ddmp-test.svision100.com/#/login) · [API 健康检查](https://ddmpapi-test.svision100.com/healthz)

终端可将 Base URL 设为 `https://ddmpapi-test.svision100.com`，沿用 `/login`、`/account` 等路径。测试 Nginx 将这些请求送入同一套 API 路由。旧版无鉴权的患者报告和训练上报接口在公网返回 403。[终端渠道查询](https://ddmpapi-test.svision100.com/channel/100001)

OSS 登录页在登录前通过 `GET /api/channel/{id}` 获取渠道展示信息。测试 Nginx 将数字渠道编号的 `GET`、`HEAD` 和 `OPTIONS` 请求转发到后端的 `/channel/{id}/branding`，浏览器仍使用原 API 地址。响应包含渠道编号、名称、标志、系统名称和页面使用的支付类型。[默认渠道查询](https://ddmpapi-test.svision100.com/api/channel/100001)

首次登记菜单时，在 DeploySys 工作目录运行以下命令。每个目标也可在终端直接执行。

```bash
python3 scripts/configure-ddmp-test.py
python3 scripts/ddmp-test-deploy.py api deploy
python3 scripts/ddmp-test-deploy.py web deploy
python3 scripts/ddmp-test-deploy.py api status
python3 scripts/ddmp-test-deploy.py web status
```

在命令末尾追加 `--server-only` 可通过终端运行 PC 服务器测试目标。OSS 测试发布凭据需要测试桶的对象读写权限。首次上传时若 OSS 返回 `403 AccessDenied`，检查测试凭据对该桶的 `oss:PutObject` 授权。

脚本从固定的 Git 提交构建。默认版本是 API `f1ac70a1`、管理端 `badebd8d`。验证其他版本与测试库兼容后，可在发布命令追加 `--commit <完整提交哈希>`。API 构建需要 JDK 8 与 Maven，管理端构建使用 x86_64 Node 14 和 `ddmp-pc` 已安装的依赖。

发布从服务器沿用 DDMP 测试运行配置。MySQL 和 MongoDB 使用 `ddmptest`，MongoDB 和 Redis 位于 `172.27.182.62`。API 就绪检查失败时恢复上一个版本，已有的版本目录保留在 `/opt/ddmp-test/releases/`。OSS 管理端先上传资源，再切换首页。发布过程中被覆盖的 OSS 对象保存在 DeploySys 的 `data/local-ddmp-test/`，供恢复使用。
