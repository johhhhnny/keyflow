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

## 安装

**一条命令**（推荐，走打包好的入口点）：

```bash
uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

装完就有 `keyflow` 命令，依赖隔离在 uv 自己的环境里，不碰系统 Python。

```bash
keyflow --version          # keyflow 0.7.0
keyflow /path/to/project   # 直接出 .keyx
```

开发（改代码用 editable 安装）：

```bash
git clone https://github.com/johhhhnny/keyflow.git && cd keyflow
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q
```

### 环境要求

- Python `>= 3.13`（已在 `3.14.4` 验证）
- 依赖全部默认装：`creator-studio-doc-format`、`uharfbuzz`、`fonttools`
  - 字体度量不是「可选增强」：缺了会退回启发式宽度（每字符恒 0.52em），
    `text-anchor` 对齐与折行判断都变糙。CLI 启动时会显式告警。
- **验收需要 macOS + Keynote**（应用可能改名，本机是 `/Applications/Keynote Creator Studio.app`）。
  非 macOS 能正常产出 `.keyx`，但不能打开验收。

---

## 作为 agent 技能安装

仓库自带一份技能定义 `skills/keyflow/SKILL.md`（含 `required_commands: [keyflow]`，
agent 发现命令缺失时就知道要装）。把它放进 agent 的技能目录即可：

```bash
ln -s "$(pwd)/skills/keyflow" ~/.hermes/skills/productivity/keyflow
```

技能里带安装命令、用法、验收方法（含 Keynote 改名探测与导入日志判据）和已知边界。

## 示例

`examples/minimal-deck/`：三页最小 deck，装完立刻能验产出。

```bash
keyflow examples/minimal-deck -o /tmp/example.keyx
# slides=3 objects=17 -> /tmp/example.keyx
```

| 页 | 演示 |
|---|---|
| 01_cover | 渐变背景 → `Slide.background`、左侧色条、两行主标题 |
| 02_chart | `<g data-pptx-replace-with="chart">` + JSON 元数据 → **原生可编辑图表** |
| 03_summary | 文字卡片 + `<tspan>` 局部加粗变色 |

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
├── pyproject.toml          # 打包元数据与依赖（单一事实来源）
├── uv.lock                 # 锁定依赖版本
├── LICENSE                 # Apache-2.0
├── .github/workflows/      # macOS CI（3.13/3.14 + uv tool 安装冒烟）
├── examples/minimal-deck/  # 三页示例，装完自检用
├── skills/keyflow/         # agent 技能定义（SKILL.md）
├── requirements*.txt       # 薄壳：-e . / -e .[dev]
├── scripts/
│   ├── svg_to_keyx.py          # CLI 入口
│   └── svg2keyx/
│       ├── __init__.py         # 公开 API (convert_deck, convert_page, ConvertContext)
│       ├── context.py          # 单次导出隔离上下文（资源池与告警）
│       ├── converter.py        # 页面与整套文稿转换主流程
│       ├── native_data.py      # 原生 Table / Chart JSON 转换
│       ├── notes.py            # 演讲者备注发现与 Markdown 清理
│       ├── paint.py            # 颜色、渐变、虚线、图片资源与 pattern
│       ├── svgpath.py          # SVG path 分词、规范化与紧包围盒计算
│       ├── text.py             # 文本框、基线标定与 tspan 拆行
│       └── transforms.py       # 2D 仿射矩阵解析与组合
└── tests/
    └── test_svg_to_keyx.py     # 单元测试与端到端 .keyx 校验测试
```

---

## 运行测试

```bash
.venv/bin/python -m pytest tests/ -q
```

---

## 远期规划

- **`.keyx` → HTML 预览（无需 Keynote）**：现在验证要开 Keynote、等窗口、截图、
  归一化，单页约 40 秒且窗口/浮层/权限都脆。一个纯标准库渲染器能把自查压到毫秒级。
  - 定位要说清：它画的是 `.keyx` 里**有什么**，不是 Keynote **会画成什么样**——
    字体回退、文本内边距、基线偏移只有 Keynote 能验证。所以它当第一道筛子，
    最终验收仍回 Keynote。
  - **不要直接搬 `keyx-preview` 技能里的 `scripts/keyx2html.py`**：实测用它渲染
    七宗罪那本，698 个文本框全空、颜色全 `none`、字号全落默认 24、背景全兜底色。
    它假定 storyboard 编译器的输出结构，我们不同：文字在 `run.string` 而非
    `text.string`，样式在 `run.style` 而非 `paragraph_properties`，背景是内联
    `Slide.background.standard` 而非 presets 引用。
  - 可复用的只有三小块：`rgba()` 的两种颜色包装兼容、`DASH` 映射、HTML 骨架。
    其余要按我们的结构重写：run 级样式、`text-anchor`、按标定基线公式排版、
    `Data/` 里的 indirect 图片、原生 `Table`/`Chart`。
  - 验收标准：与 Chrome 渲染的 SVG 真值对比，单页 diff 应 < 2%；超过就说明
    基线或 run 样式映射有问题（这也能反查转换器本身）。
- 动画与转场配置支持（`animations.json`）
- 旁白音频嵌入
- 将静态页面转换成适合 Magic Move（神奇移动）的连续帧（保持跨页稳定对象 `identifier` 与渐进拆帧）
