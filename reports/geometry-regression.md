# Logo Print Studio 本地几何回归检测报告

执行时间：2026-12-16T16:33:18.869661+08:00（Asia/Shanghai）

本轮结果：**6 / 6 通过**。
本轮输入为 2 张上一版已确认的平面设计和 4 个程序构造的通用几何样本。
没有调用真实 GPT Image API，没有执行切片器或实物打印；不代表全部历史 13 张原图回归。

## 实际运行结果

| 样本 | 结果 | 预览像素 | 表层色块 | 3MF 零件 | 运行秒数 |
| --- | --- | --- | ---: | ---: | ---: |
| heart | 通过 | 2048 × 1933 | 2 | 6 | 5.688 |
| green_chat | 通过 | 2019 × 2048 | 2 | 6 | 3.385 |
| shared_colour_circle | 通过 | 2046 × 2048 | 4 | 8 | 2.601 |
| closed_and_open_space | 通过 | 2048 × 913 | 2 | 6 | 1.814 |
| border_contact | 通过 | 2048 × 1537 | 1 | 5 | 2.008 |
| letter_like_strokes | 通过 | 2048 × 868 | 2 | 6 | 1.782 |

## 共享边界修复记录

只有与外环在 Point/MultiPoint 处接触、面积不超过 `min(0.02 mm², 宿主色块面积 × 0.005)` 的微孔可以自动修复。
修复将微孔归入宿主色块，并从邻色精确扣除同一区域，再重建共享分区；较大点接触孔和主体真实孔洞均阻止导出。
最终重叠和覆盖误差仍使用 1e-7 mm² 门限，未通过放宽门限跳过问题。

- `shared_colour_circle`：从色块 3 转入色块 1，面积 **0.00012318475 mm²**。

## 检测依据

- 通过真实 `recognize_master → generate_master` 路径运行；使用本地 Potrace 和历史建模代码。
- 预览长边为 2048 像素；SVG 能独立解析，SVG 哈希写入 3MF 的 `Metadata/logo_print_studio.json`。
- 导出表层的 X/Y 顶点和三角形索引与缓存母版逐项相等；生成过程只改变 Z。
- 独立解析 SVG 后再与网格顶面投影比较，面积误差门限 1e-7 mm²，边界 Hausdorff 距离门限 1e-8 mm。
- 所有导出网格必须水密、正体积；重新读取 3MF XML 后逐个核验零件、三角形和相对顶点坐标。
- 核验 3MF ZIP CRC、两盘顺序、耗材色槽数、温度/风扇参数行数和换色矩阵。
- 封闭孔洞自动填白，外界连通的开放区域保持开放，由独立单元测试检查。

上述数值是矢量母版与网格之间的一致性门限，不是声称识别相对原始品牌设计具有该精度。
历史 Potrace 曲线离散容差为 0.008 mm；原始分辨率和已确认设计本身也会影响最终轮廓。

## 保留的生产配置

原模板中记录设备为 `Bambu Lab P2S`，喷嘴及线宽为 0.2 mm，层高为 0.1 mm；
Logo 使用 Arachne，标准件保留既有设置。以上描述模板内容，没有假定用户当前设备型号。

耗材数组按前三个标准件槽和第四个 Logo 模板槽扩展；喷头温度等按耗材变体行扩展。
旧模板的 8 个 `filament_dev_*` 干燥设置字段缺少分组计数元数据，保留原值，未宣称已验证这些设备分组。

参数分类依据 Bambu Studio 官方源码：
[Preset.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Preset.cpp)、
[PrintConfig.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp)、
[PresetBundle.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PresetBundle.cpp)。

## 冻结资产 SHA-256

| 文件 | SHA-256 |
| --- | --- |
| standard171.3mf | `3b0eb731e6df5cdca771c7d502d0dd3b4ab79f8559384d741abb00c1fbb319e9` |
| template.3mf | `bca40bb4cc3102fff2f50f0cc9a4357547f3417625e593d6448bfdcf4186c635` |
| reference.3mf | `71e06328c239852cbce0ffd19dbd48bca5853ec7953dc393c182506c127b2369` |
| standard.stl | `b4f4228695ff325e07f0d8fbb2a2881df822442ec771961e7dbd7619520f1447` |
| stem156.stl | `060062507cb9c4397bd47c1b2f5fb2a1636adb93dabb2da73ad5d2d77be1e00e` |

执行前后资产保持一致：**True**。
