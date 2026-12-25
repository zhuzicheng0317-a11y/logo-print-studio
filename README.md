# Logo 打印工作站 · V11.4 云端 Blender

本版为 GPT 网页入口 + 云端 Blender 后端 + 团队自带 OpenAI、阿里云百炼或火山方舟 API Key 方案。保留原 Heritage/Potrace 矢量母版、白色封闭孔洞填充和 V1.6.6 B 标准件及双盘配置。普通使用者不需要安装本机软件。

- [部署与协作说明](DEPLOY_CLOUD.md)
- [历史 V10.1 文档](README_V10.1.md)
- [GPT 网站](https://logo-print-studio.forgivingdell32.chatgpt.site)
- [实际回归验证](test-report/report.json)

后台只接收确认设计的共享矢量几何数据，真实 Blender 无界面创建和验证模型网格，再输出彩色 3MF。未接通一台真实云端服务器之前，网站不能生成新 3MF。生图 Key 每次由每位同事自己提供；不需要管理员的 Key。

当前线上后端通过 Render 的既有 Docker 服务部署。也可自行部署到具备 Docker/HTTPS/Blender 的服务器；普通使用者无需安装本地组件。公开入口使用 site-proxy 内的前端和网关，根目录历史本机入口保留。


## V11.4 新增火山方舟双模型

在公开工作站选择“火山方舟 · 豆包双模型”，填写个人火山方舟 API Key（中国大陆北京），需开通两个模型：

- 视觉理解：`doubao-seed-2-1-pro-260915`，Responses API。
- 平面重绘：`doubao-seedream-5-5-261028`，Image Generation API，2K PNG、纯白背景提示、无水印。

先分析原始图像的形状、文字、固有色、封闭孔洞、光影和细节；结构化描述仅作为重绘参考，不执行模型生成的代码。第二步仍使用原始图片作为造型依据。双阶段任一失败均不生成新设计证明，不自动重试或跨供应商回退。模型列表检查不生图，不代表账户具备实际推理权限。生成设计需人工确认，随后云端建模不再调用付费 API。Key 经 HTTPS 后端转发，应用不持久保存；服务商自身的数据处理规则以其条款为准。

- [方舟 API 快速开始](https://docs.volcengine.com/docs/ark/quick-start?lang=zh)
- [图片 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh)
- `node site-proxy/build.mjs` 生成可部署网关；`node site-proxy/test-gateway.mjs`、`node site-proxy/test-ui.mjs`、`python -m unittest test_volcengine_image test_aliyun_image` 运行无费用模拟测试。
- 本版没有真实个人 Key，模拟测试不是线上付费生图质量验证。

## V11.5 自动扁平化分流（公开入口）

上传图片后，服务端本地评估有效分辨率、稳定色块、非边缘连续颜色变化及透明度。清晰平面设计直接使用原图，无需输入 API Key；渐变、反光、复杂纹理或无法可靠判断时保留 AI 重绘流程。用户仍可主动重绘。自动判断不修改原始图片、不调用生图 API；仅对服务端判断通过且与原图内容及会话绑定的证明允许直接建模。人工确认、共享矢量母版、几何质量拦截及 Blender/3MF 输出仍保留。此机制是保守的图像质量启发式，而非语义识别，复杂图案可能需要人工判断。

## V11.6 白色背板局部加固

保留 V11.5 的原图直用/AI 重绘分流、颜色母版、V1.6.6 B 双盘和标准榫头。仅修改背板 XY 几何：沿已有连接路径将名义桥宽 2.3 mm 提升至 3.2 mm（四个及以上主体岛或三个及以上真实孔洞为 3.6 mm），以 1.8 mm 直径的形态学检测识别薄弱长颈及孔边，局部额外扩宽最多约 0.6 mm/边；保留原背板、正面颜色轮廓、3.6 mm 背板厚度及榫头尺寸。对已有真实封闭孔洞保留中心开口，不使用全局凸包。受形状及边缘裁剪约束，名义桥宽不是每处实际最小壁厚保证。若加固网格失败，回退原版并提示用户检查。几何水密不等于实物强度，实际打印需检查切片和试印。
