# Logo 打印工作站 · Flat V11 云端 Blender 部署说明

## 使用架构
同事始终通过已授权的 ChatGPT 网站登录。上传原图 → 可选 GPT Image 扁平化（自己的 Key）→ 确认 → Potrace/Heritage 统一矢量母版 → 生成网格 → 真实 Blender 无界面重建并校验 → V1.6.6 B 双盘 3MF。没有 Key 也能使用识别与建模。
不是本机工作站。浏览器无需安装 Blender、Python 或打开端口。没有 Render 依赖。云服务器仍需管理员部署，不能只靠 ChatGPT Sites/Cloudflare Worker 运行原生 Blender。

## 管理员安装（不是普通同事的步骤）
1. 准备支持 Docker Compose、HTTPS 和原生 Blender 的 Linux 服务器（建议试用 2–4 vCPU / 4–8 GB 内存，按实测调整）。外部 DNS 域名指向服务器，开放 TCP 80/443。服务器需能访问官方 OpenAI API 与依赖源。不要开放 8765 到公网。
2. 解压目录，复制 .env.example 为 .env。填写自己的服务器域名；用密码管理器生成至少 32 位随机后端令牌 STUDIO_TOKEN。这个令牌与 OpenAI Key 无关，不能写进代码或给普通同事。
3. 在服务器目录执行 docker compose up -d --build。Caddy 自动申请 HTTPS 证书（域名和网络需正常）。镜像安装 Blender、Potrace、Cairo、Python。检查 docker compose logs 和 https://真实域名/health，要求 blender_available=true 且 blender_required=true。
4. GPT 网站由 site-proxy/gateway.mjs 提供固定 HTTPS API 网关。管理者配置 Sites 的 BLENDER_ORIGIN（https://真实域名）、BLENDER_GATEWAY_TOKEN（与 STUDIO_TOKEN 相同，标记为 secret）。重新发布站点。禁止将服务令牌、OpenAI API Key 写入网页、仓库、公开环境变量或日志。
5. 从已有 GPT 网站登录，验证“云端 Blender 服务已连接”。上传样本；先用无 Key 路径识别并导出，之后用自己的 API Key 检查连接并进行一次真实生图。验证同事账号独立工作；检查切片双盘、0.2 mm 线宽和装配。用户按需付 OpenAI API 生图费用；云主机有自身费用。
6. GitHub 协作：在原私有仓库 v11-cloud-blender 分支审核新版；Merge 后按团队部署流程在公司服务器拉取发布分支，重新构建容器。未通过实测不要替换旧生产版本。Sites 网关版本也需同步，发布入口 https://logo-print-studio.forgivingdell32.chatgpt.site 。

## 密钥与访问
- GPT 网站保留现有私有/邀请授权；网关强制要求 ChatGPT 访客身份，并将用户 ID 和页面随机会话派生为隔离的后端会话。
- 仅 AI 请求传递请求者的 Key；后端固定官方 API 地址、独立 SDK 客户端、禁止重定向和自动重试，不写文件/数据库/日志、不使用站长 Key。只在公司信任的服务填写，关闭/刷新页面后重新填写。
- 网关与后端以独立令牌通信，不暴露给同事。后端直接访问（管理员测试）仍需要该令牌。不要在源代码、截图或聊天中分享密钥。
- 检查连接只查询模型访问权，不代表有生图额度。AI 可能更改文字和造型，因此必须人工确认。
- Blender 采用已有矢量网格数据建立 bpy 网格、校验边拓扑和体积；3MF 用原始高精度顶点导出，避免浮点转换导致色块缝隙。默认检测失败阻断导出。它不是将图片交给 Blender 重新识别。
- 网站尚未接通后端时明确显示未连接，禁用相关功能。无假结果。

## 实测与尚未验证
2026-12-16 在开发运行环境的 Blender 4.3.2 上实际通过 Toyota 已确认的平面设计，7 个网格非流形边均为 0，双盘及 3MF ZIP 校验成功。真实生图调用未进行（无 API Key）。Docker 镜像构建、HTTPS、远程网关到实际服务以及切片/实物打印仍需在正式主机复验。报告见 test-report。
