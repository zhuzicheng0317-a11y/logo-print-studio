# ChatGPT 网站网关（GPT Image 专版 V11.1）

`index.mjs` 是已构建的自包含 Worker ES module；`gateway.mjs` 是网关逻辑。新版 GPT 站点取消原图直接识别、资源检索、独立 SVG 识别入口；必须调用 GPT Image 生图、确认后，才能建立几何并导出 3MF。成功的 AI 图及几何母版由网关签发访客/页面会话绑定的校验标记，防止旧路径绕过。Render 内部几何引擎及历史打印模板不变。站点前端资源内嵌在 `index.mjs` 的 ASSETS 对象中；独立 Render 前端源码仍属历史运行入口，不作为新版 GPT 网站发布源。

部署到原 Sites 项目时，构建产物为 `dist/server/index.js`，保留项目身份 manifest。环境变量 BLENDER_ORIGIN 和 BLENDER_GATEWAY_TOKEN 仅由管理员在 Sites 配置。个人 API Key 仅用于生图请求，不持久化。

运行 `node site-proxy/test-gateway.mjs` 验证 GPT 唯一路径、失败拦截、图片/母版签名、用户隔离、API Key 范围及网页路由。Render 不需要重新部署。
