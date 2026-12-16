# Logo 打印工作站 · Flat V11 云端 Blender

本版为 GPT 网页入口 + 云端 Blender 后端 + 团队自带 OpenAI API Key 方案。保留原 Heritage/Potrace 矢量母版、白色封闭孔洞填充和 V1.6.6 B 标准件及双盘配置。普通使用者不需要安装本机软件。

- [部署与协作说明](DEPLOY_CLOUD.md)
- [历史 V10.1 文档](README_V10.1.md)
- [GPT 网站](https://logo-print-studio.forgivingdell32.chatgpt.site)
- [实际回归验证](test-report/report.json)

后台只接收确认设计的共享矢量几何数据，真实 Blender 无界面创建和验证模型网格，再输出彩色 3MF。未接通一台真实云端服务器之前，网站不能生成新 3MF。生图 Key 每次由每位同事自己提供；不需要管理员的 Key。

本版不需要 Render。后端可以部署到任何满足 Docker/HTTPS/Blender 资源要求的服务器；管理员执行部署，不要求普通用户运行本地组件。
