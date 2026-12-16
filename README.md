# Logo 打印工作站 · Flat V10.1

团队自带 OpenAI API Key 版。每位同事在网页填写自己的 Key，完成 Logo 平面化设计后，使用保留的 Heritage / Potrace 本地引擎生成 SVG 和双盘 3MF。网站所有者不需要提供统一的 OpenAI Key。

**完整程序、历史算法模块、原始标准件及打印模板都在本仓库中。** 不依赖 Render；GitHub 用于团队协作和版本管理。

## 同事怎么用

1. 启动工作站，打开页面，上传 PNG、JPEG 或 WebP。
2. 如需 AI 平面化，在「自己的 API」中填写个人或公司分配给自己的 OpenAI API Key，选择模型。可以先点击「检查连接」。检查仅查询模型可见性，不生成图片，不代表生图权限或余额已经验证。
3. 点击「AI 平面化」。本次图像编辑通过 OpenAI 官方 Images API 发出，费用计入该 Key 所属项目。生成失败不会自动重复计费调用。
4. 核对文字、比例和色块，确认设计。也可选择直接使用原图，跳过 AI。
5. 设置尺寸、主体色数和白色填充方式，生成二维矢量预览。默认保留封闭孔洞白色填充。
6. 生成模型并下载 SVG、2048 像素长边预览、3MF。二维母版及 3MF 使用同一份最终表层几何数据。

没有 Key 也可以使用本地识别、SVG 和 3MF。只填写 ChatGPT 账号或拥有 ChatGPT 订阅不能代替这里的 API Key。

## 启动方式

### 方式一：Docker Desktop / Linux Docker

在项目目录运行：

```sh
docker compose up --build
```

打开 **http://localhost:8765**。容器安装 Cairo 和 Potrace，不需要在 Windows 手动配置 DLL；端口仅发布到本机。这个配置是本地工作站入口，不是已经发布的团队公网网址。

停止：

```sh
docker compose down
```

### 方式二：Python 本地运行

建议 Python 3.12，依赖版本记录在 `requirements.txt`。Windows 运行 `start.bat`；macOS / Linux 运行 `./start.sh`。脚本创建项目自己的虚拟环境，不向全局 Python 安装依赖。

系统还需要 **Potrace 动态库和 Cairo**。Debian / Ubuntu 可安装 `libpotrace0`、`libcairo2`；Windows 如果已有兼容的 Potrace DLL，可通过 `POTRACE_LIBRARY` 指定绝对路径，Cairo 动态库需在系统可发现的位置。Windows 未配置这些库时，建议使用 Docker 方式。

也可手动执行：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/doctor.py
.venv/bin/python app.py --no-browser
```

默认 Python 入口是 **http://127.0.0.1:8765**。`doctor.py` 检查依赖和标准件，不检查或调用任何 API Key。

## 多人使用与 Key 处理

- Key 只保存在当前网页输入框/页面内存中。刷新页面或点击清除后需要重新填写；程序不使用 localStorage、sessionStorage、Cookie、数据库或文件保存 Key。
- 只有「检查连接」和「AI 平面化」发送 Key。请求先到本工作站后台，由后台发送给固定的 OpenAI 官方 HTTPS 接口。**因此只在自己运行或公司信任的工作站上填写 Key。**
- 每次请求使用独立 SDK 客户端；不改变服务器环境变量，不使用站长的默认 Key，不继承站长的组织或项目选择。不同同事的请求互不覆盖。
- 没有任意第三方 API 地址输入框；程序不跟随上游重定向。服务器需要能直接访问 `api.openai.com`；当前适配器不自动读取系统代理环境变量。
- API 错误转成固定中文提示，不回显上游原始错误。本站不记录请求体或请求头；部署时也不要让反向代理记录这些敏感内容。
- 本地 SVG 母版在服务端内存中按页面会话隔离，保存约 30 分钟，每页最多 3 份、全站最多 16 份。过期、刷新页面或重启服务后需要重新识别。
- 「工作站访问令牌」只用于公司站点访问，与 OpenAI API Key 是两个不同字段。

程序没有实现第三方「GPT 账号登录」。如果后续放入你创建的「logo打印」Studio，需由该平台或公司网关处理用户登录和访问权限；不能把聊天账号会话当作 OpenAI API Key。

已核实的 ChatGPT Sites 托管入口支持静态页面或 Cloudflare Worker ES module，不能原样运行本项目的 CPython、Potrace/Cairo 动态库及本机进程。Sites 可以承担 ChatGPT 登录与网站界面，完整建模后台仍需部署到可运行 Python/容器的公司电脑或服务器，再经 HTTPS 接入。仓库准备完成不等于这个在线运行环境已经建立。

## 集中部署给同事

可让同事各自在本机运行，或由公司部署一个有 HTTPS 的工作站。集中部署时：

- Python 服务默认继续监听 `127.0.0.1`，由公司 HTTPS 网关转发。
- 设置 `STUDIO_PUBLIC_ORIGIN` 为实际来源，例如 `https://logo.example.com`；设置独立的、至少 16 位随机 `STUDIO_TOKEN`。
- 公司网关可进一步接入现有 SSO；本项目自带的是访问令牌，不是多角色账户管理。
- 网关保留原始 Host，允许 20 MB 请求体，图像生成响应超时至少 210 秒。示例见 `deploy/Caddyfile.example`。
- 不需要配置 `OPENAI_API_KEY`。程序有意忽略它，避免集中站误用网站所有者的额度。

`.env.example` 仅为配置说明，Python 不会自动读取它。将站点设置注入进程环境或部署服务配置即可。示例域名不是已经部署的网址。

## 本次集成修复

- 增加同事自带 Key、模型选择、连接检查、清除、脱敏错误以及零自动付费重试。
- AI 输出需要人工确认；换图、换参数或重新生成设计时，旧预览和下载立即失效，防止导出上一张 Logo。
- 修正「已确认 AI 图」被无条件强制凸包填充的问题。默认执行自动白填充，强制外轮廓填充只作为高级选项。
- 先统一色块平面边界，再冻结实际表层网格；SVG 从这份网格的顶面生成，导出只调整 Z 高度。3MF 内写入 SVG 母版 SHA-256 以供追溯。
- 统一边界使用完整浮点精度输出，不再对每个色块在序列化时独立截断坐标。
- 微小色块孔洞若与其外轮廓仅点接触，会形成非流形挤出边；仅在不改变整体轮廓、孔面积不超过 0.02 mm² 且不超过宿主区域 0.5% 时，执行一次共享区域转色修复并记录面积。较大点接触孔、主体真实孔洞和超限改动会阻止导出，不进行单色块独立圆滑回退。
- 修复历史模板的耗材列表长度：按实际颜色数量同步普通耗材字段、喷头变体字段及耗材索引，保留前三个标准件的材料设置。
- 原始 `template.3mf`、`standard171.3mf`、`reference.3mf`、两个 STL 标准件保持原始 SHA-256。旧 `legacy/`、`v8_experiments/` 和本地资产库一并保留。

## 打印与识别边界

当前默认最大边长 30.83 mm（可调 15–80 mm），白背板 3.6 mm，表层默认 0.6 mm，主体最多 3 色、白色另计。完整花盆、土盖、枝干和插接结构沿用历史模型。标准件盘按对象打印，Logo 盘按层打印。

保留的模板包含 Bambu Lab P2S、0.2 mm 喷嘴/线宽、0.1 mm 层高及 Arachne 设置。**这是模板原有配置，不代表已经确认你的具体打印机。** 在切片器中选择实际机器并检查装配、材料和逐件打印间距。

本次是网站/API/矢量母版整合；没有新增品牌名称专用建模分支。原始输入不会静默缩到 600 像素；超过处理上限时明确拒绝：12 MiB 文件、2000 万像素或单边 8192 像素。2048 预览是从最终几何渲染，不是把低清截图简单放大后作为模型。

复杂文字和低清图仍应人工检查。现有相似度资产库、历史平面化算法与试验模块不等同于对所有 Logo 的正确性保证。原模板的 `filament_dev_*` 干燥设备配置缺少分组信息，本次原样保留，未验证该组设备配置。

## 实际测试与复现

全部测试不需要真实 API Key：

```sh
python -m unittest discover -s tests -p 'test_*.py' -v
python scripts/regression.py --output results/regression
```

回归包括两张以前已通过的平面图，以及四色圆、封闭/开放负空间、触及图片边缘和类文字细笔画等通用样本；检查实际 SVG、表层网格、3MF 解包/重新读入、双盘设置及标准件哈希。详细本轮结果见 `reports/`。

浏览器端到端脚本：

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python app.py --no-browser
# 另一个终端，按脚本帮助运行
python scripts/test_browser.py --help
```

浏览器中的 AI 响应使用明确的模拟路由；本地矢量化和 3MF 由真实程序执行。没有在本轮测试中调用付费图像服务，也没有实际切片或实物打印。CI 工作流以相同原则验证，不需要配置任何 OpenAI Secrets。

## 官方接口依据

- [OpenAI Python Images edit](https://developers.openai.com/api/reference/python/resources/images/methods/edit)
- [OpenAI API Key 安全说明](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety)
- [Bambu Studio 耗材选项](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Preset.cpp)
- [Bambu Studio 喷头变体参数](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp)

## 团队继续开发

同事获得仓库权限后，拉取代码 → 新建分支 → 修改和测试 → 提交 Pull Request → 合并。具体约定见 `CONTRIBUTING.md`。仓库不包含真实 API Key；不要把 Key、`.env` 或客户上传内容加入 Git。

## 固定网站团队版

网站：https://logo-print-studio.forgivingdell32.chatgpt.site

团队同事下载 Windows/Mac 合并包后，完整解压，按平台 README 安装原生库和 Python，再双击启动文件。网页通过一个受控的跨窗口制作单协议连接本机；本机 API 不开放跨域。生成的 SVG、PNG、3MF 可回传网站。手动制作单导入是备用流程。密钥只在本机当前页面填写，不进入制作单、网站或 GitHub。

修改团队网页请编辑 `website/`；本机 UI 在 `index.html`、`static/`。共享协议由 `static/project-contract.mjs` 定义。发布前运行 `python scripts/package_team.py --zip /path/logo-print-studio-windows-mac.zip --site /path/dist`。默认固定端口 8765。Native dependencies required: Windows MSYS2 UCRT64 Cairo/Potrace, macOS Homebrew Cairo/Potrace. 不依赖 Render。
