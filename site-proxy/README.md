# Logo V11.3 双 AI 生图服务

公开 ChatGPT Site 入口支持个人 OpenAI Key 或阿里云百炼 DashScope Key。两者经专用请求头、HTTPS、Render 后端调用；密钥不持久化。阿里云地域与业务空间需匹配，除美国地域外连接检查需提供 workspace ID；生图可使用共享域名，取决于账号支持。图像确认后使用原有几何及 Blender 3MF 引擎，打印配置和标准件不变。只允许经过网关签名的 AI 设计进入建模；匿名及登录访客会话隔离。

运行 `node site-proxy/test-gateway.mjs` 和 `python -m unittest test_aliyun_image`（依赖已安装）执行模拟接口测试；实际生图须有效个人 Key。

ChatGPT Sites 内发布 `dist/server/index.js`（对应 index.mjs），配置既有 BLENDER_ORIGIN 和 BLENDER_GATEWAY_TOKEN。Render 使用 v11-cloud-blender 分支自动部署；独立 Render 前端保留历史入口。
