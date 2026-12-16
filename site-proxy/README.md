# ChatGPT 网站网关
index.mjs 是已构建的自包含 Worker ES module；gateway.mjs 是易于审核的 API 网关逻辑。
刷新前端资源时，用 index.html、static/styles.css、static/app.js、static/viewer.js 和 static/project-contract.mjs 的文本更新 index.mjs 中的 ASSETS。保持原有备用 GPT 流程资源。
部署到已有 Sites 项目时，构建产物为 dist/server/index.js，保留其项目身份 manifest，删除 static.directory。API 请求仅转发固定 HTTPS 主机。环境变量 BLENDER_ORIGIN 与 BLENDER_GATEWAY_TOKEN 必须由管理员在 Sites 配置。
运行 node site-proxy/test-gateway.mjs 检验路由白名单、用户隔离和密钥范围。未配置后端时返回 503，不伪造结果。
