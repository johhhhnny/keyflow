# KeyFlow — Direct SVG to Native Keynote (`.keyx`) Converter

KeyFlow 为基于 SVG 生成可编辑演示文稿的 AI 工作流（如 [ppt-master](https://github.com/hugohe3/ppt-master)）提供**直接从 SVG 生成原生 `.keyx`（Keynote Interchange Format）** 的能力。

与「SVG → PPTX → Keynote 导入」的间接路线不同，KeyFlow 基于 Apple 官方的 `creator-studio-doc-format` 库，直接将 `svg_output/*.svg`、本地图片资源、演讲者备注以及内联图表/表格数据编译为经过校验的原生 `.keyx` 文档。

---

## 核心特性

- **直出原生 `.keyx`**：跳过 `.pptx` 中转，直接构建 `KeyxDocument` 并通过 `validate_document` 预保存校验。
- **精确路径与紧包围盒**（`svg2keyx/svgpath.py`）：
  - 兼容紧凑数字写法（如 `-10-20`、`.5.3`）。
  - 将 `H/V/S/T/Q/A` 统一规范化为绝对 `M/L/C/Z`，并通过三次贝塞尔极值解析解计算紧包围盒，避免 Keynote 拉伸曲线导致变形。
- **完整坐标变换与复用**（`svg2keyx/transforms.py`、`converter.py`）：
  - 支持 `<g>` 及图形/文本元素上的 `translate`、`scale`、`rotate`、`skewX`、`skewY`、`matrix` 变换传播。
  - 支持 `<use href="#...">` 复用展开与 `<clipPath>` 图片裁剪（转为带 `ImageFill` 的原生 `Shape`）。
- **Keynote 真机标定排版**（`svg2keyx/text.py`）：
  - 基于实测基线系数计算文本框位置，支持 `PingFang SC` / `Arial` 度量映射与 `text-anchor` 对齐。
  - 支持 `<tspan>` 样式继承（含父级 `fill` 继承）以及带 `x`/`y`/`dy` 的多行自动拆行定位。
- **背景合成与资源去重**（`svg2keyx/paint.py`、`converter.py`）：
  - 自动将页首满版 `data-pptx-role="background|decoration"` 图层合成为 `Slide.background`。
  - 支持本地路径与 `data:` URI 图片资源，按内容 SHA-1 自动去重。
- **演讲者备注**（`svg2keyx/notes.py`）：
  - 按 `ppt-master` 约定自动发现备注（优先级：`notes/<stem>.md` → `notes/slideNN.md` → `notes/total.md`），清理 Markdown 标题后写入 `Slide.note`。
- **原生图表与表格**（`svg2keyx/native_data.py`）：
  - 识别 `<g data-pptx-replace-with="table|chart">` 中的 `<metadata type="application/json">`，直接映射为 Keynote 原生可编辑 `Table` 与 `Chart`（支持柱状/条形/堆叠/折线/面积/饼图/环形/散点图，不支持的类型优雅回退至 SVG 图形子树）。

---

## 环境要求

- Python `>= 3.13`（已在 Python `3.14.4` 验证）
- 依赖见 `requirements.txt`：`creator-studio-doc-format`，以及 `uharfbuzz` + `fonttools`
  （真实字体度量；缺了会退回启发式宽度，文本宽度只是估算，测试也会红）
- 建环境：

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
```

---

## 快速使用

```bash
# 1. 转换 ppt-master 项目目录（自动读取 svg_output/ 与 notes/，默认输出到 <项目目录>/exports/<项目名>.keyx）
python scripts/svg_to_keyx.py /path/to/ppt_project

# 2. 指定输出路径
python scripts/svg_to_keyx.py /path/to/ppt_project -o /path/to/output.keyx

# 3. 转换纯 SVG 目录或单个 SVG 文件
python scripts/svg_to_keyx.py /path/to/svg_dir -o deck.keyx
python scripts/svg_to_keyx.py /path/to/slide.svg -o slide.keyx
```

### 常用参数

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `-o`, `--out` | 指定输出 `.keyx` 路径 | 项目目录为 `exports/<name>.keyx` |
| `--with-notes` / `--no-notes` | 是否嵌入 `notes/` 中的演讲者备注 | 开启 |
| `--native-charts-and-tables` / `--no-native-charts-and-tables` | 是否将带 JSON 元数据的图表/表格转为 Keynote 原生对象 | 开启 |

---

## 项目结构

```text
keyflow/
├── scripts/
│   ├── svg_to_keyx.py          # CLI 入口
│   └── svg2keyx/
│       ├── __init__.py         # 公开 API (convert_deck, convert_page, ConvertContext)
│       ├── context.py          # 单次导出隔离上下文（资源池与告警）
│       ├── converter.py        # 页面与整套文稿转换主流程
│       ├── native_data.py      # 原生 Table / Chart JSON 转换
│       ├── notes.py            # 演讲者备注发现与 Markdown 清理
│       ├── frames.py           # 神奇移动拆帧（渐进帧、depth 分组、identifier 重写）
│       ├── paint.py            # 颜色、渐变、虚线、图片资源与 pattern
│       ├── svgpath.py          # SVG path 分词、规范化与紧包围盒计算
│       ├── text.py             # 文本框、基线标定与 tspan 拆行
│       └── transforms.py       # 2D 仿射矩阵解析与组合
└── tests/
    └── test_svg_to_keyx.py     # 单元测试与端到端 .keyx 校验测试
```

---

## 神奇移动拆帧（Magic Move）

`.keyx` 不表达转场和动画（官方 242 个 schema 里没有 `transition` / `animation`），
但神奇移动是**转场**，只关心「两张幻灯片之间有什么变化」。所以把一张终帧拆成 N 张
「内容只增不减」的帧，帧间用神奇移动，就能一步步展示出来。

```bash
# 1) 先导出结构清单，按它写计划（id / 类型 / 字号 / 位置 / 文字）
python scripts/svg_to_keyx.py /path/to/project --dump-structure structure.json

# 2) 按计划拆帧
python scripts/svg_to_keyx.py /path/to/project -o deck.keyx \
  --magic-move-plan plan.json

# 没有计划时的兜底：满版背景先出 → 字号分层 → 阅读顺序
python scripts/svg_to_keyx.py /path/to/project -o deck.keyx --magic-move-auto --max-steps 4
```

计划格式（`objects` 里可以写对象 id，也可以用 `~文字片段` 按内容匹配，`*` 表示本页剩余全部）：

```json
{"slides": {"2": {"steps": [
  {"label": "标题",   "objects": ["s02-o000", "s02-o001"]},
  {"label": "第一条", "objects": ["~建厂的钱台积电出"]},
  {"label": "其余",   "objects": ["*"]}
]}}, "default": "last"}
```

拆帧后的约定：

- 第一帧 `depth=1`、其余 `depth=2` —— 导航器里整组折成一条，选中父页即选中整组；
- 每帧的 `identifier` 重写为 `<原 id>@fNN` —— 官方 validator 要求全文档唯一；
- 最后一帧与原始页逐对象一致；演讲者备注只留在第一帧；
- `--magic-move-mode fade` 保留全部对象只改 `opacity`，观感更平滑，但依赖 Keynote
  把两帧的对象认成同一个；`Group` 没有 `opacity` 字段，含 group 的页会自动退回累积式。

**转场本身要在 Keynote 里加一次**：导航器 `⌘A` 全选 → 右侧「动画效果」→ 神奇移动。

## 运行测试

```bash
.venv/bin/python -m pytest tests/ -q
```

---

## 远期规划

- 动画与转场配置支持（`animations.json`）
- 旁白音频嵌入
- ~~将静态页面转换成适合 Magic Move（神奇移动）的连续帧~~（已实现：`svg2keyx/frames.py`，
  `--magic-move-plan` / `--magic-move-auto`；注意 `.keyx` 的 `identifier` 必须全文档唯一，
  跨页「同一个对象」靠 Keynote 自己的启发式配对，不是靠 identifier）
