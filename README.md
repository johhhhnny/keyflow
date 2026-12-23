# KeyFlow — SVG 直转原生 Keynote（`.keyx`）

Turn SVG slides into native, editable Apple Keynote (`.keyx`) files — no PPTX round-trip.
First-class support for [ppt-master](https://github.com/hugohe3/ppt-master) decks.

[![test](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml/badge.svg)](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue.svg)](pyproject.toml)

![KeyFlow 流程：SVG 演示稿 → keyflow → 原生 .keyx](docs/assets/pipeline.svg)

把 SVG 演示稿直接编译成 **Keynote 原生可编辑的 `.keyx`**
（Keynote Interchange Format，Apple 官方开放格式）。
输入可以是 ppt-master 项目目录（自动读取 `svg_output/` 与 `notes/`，图表/表格
转原生对象、备注自动嵌入），也可以是任意工具产出的 SVG 目录或单个 SVG 文件。
ppt-master 输入经过深度优化、保真度最高；其他来源的 SVG 按通用规则转换。

与「SVG → PPTX → Keynote 导入」的间接路线不同，KeyFlow 基于 Apple 官方的
`creator-studio-doc-format` 库直接构建文档，并在保存前跑官方 `validate_document` 校验。
产物里的文字、图表、表格都是原生对象——不是一张贴上去的图。

---

## 核心特性

- **直出原生 `.keyx`**：跳过 `.pptx` 中转，直接构建 `KeyxDocument` 并通过 `validate_document` 预保存校验。
- **精确路径与紧包围盒**（`svg2keyx/svgpath.py`）：
  - 兼容紧凑数字写法（如 `-10-20`、`.5.3`）。
  - 将 `H/V/S/T/Q/A` 统一规范化为绝对 `M/L/C/Z`，并通过三次贝塞尔极值解析解计算紧包围盒，避免 Keynote 拉伸曲线导致变形。
- **完整坐标变换与复用**（`svg2keyx/transforms.py`、`converter.py`）：
  - 支持 `<g>` 及图形/文本元素上的 `translate`、`scale`、`rotate`、`skewX`、`skewY`、`matrix` 变换传播。
  - 支持 `<use href="#...">` 复用展开与 `<clipPath>` 图片裁剪（转为带 `ImageFill` 的原生 `Shape`）。
- **Keynote 真机标定排版**（`svg2keyx/text.py`、`fonts.py`）：
  - 基于实测基线系数计算文本框位置，支持 `PingFang SC` / `Arial` 度量映射与 `text-anchor` 对齐。
  - 字宽用 uharfbuzz 量真实字体，支持 CSS 字体栈与语义回退（`monospace` → Menlo 等）。
  - 支持 `<tspan>` 样式继承（含父级 `fill` 继承）以及带 `x`/`y`/`dy` 的多行自动拆行定位。
- **背景合成与资源去重**（`svg2keyx/paint.py`、`converter.py`）：
  - 自动将页首满版 `data-pptx-role="background|decoration"` 图层合成为 `Slide.background`
    ——背景是幻灯片属性而非内容对象，不占对象数、不参与转场。
  - 支持本地路径与 `data:` URI 图片资源，按内容 SHA-1 去重，多页引用同一张图只占一份空间。
- **演讲者备注**（`svg2keyx/notes.py`）：
  - 按 `ppt-master` 约定自动发现备注（优先级：`notes/<stem>.md` → `notes/slideNN.md` → `notes/total.md`），清理 Markdown 标题后写入 `Slide.note`。
- **原生图表与表格**（`svg2keyx/native_data.py`）：
  - 识别 `<g data-pptx-replace-with="table|chart">` 中的 `<metadata type="application/json">`，直接映射为 Keynote 原生可编辑 `Table` 与 `Chart`（支持柱状/条形/堆叠/折线/面积/饼图/环形/散点图，不支持的类型优雅回退至 SVG 图形子树）。

---

## 安装

**一条命令**（推荐）：

```bash
uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

装完就有 `keyflow` 命令。依赖隔离在 uv 自己的环境里，不碰系统 Python。

```bash
keyflow --version    # keyflow 0.7.1
```

升级 / 重装加 `--force`：

```bash
uv tool install --force --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

**开发**（改代码用 editable 安装）：

```bash
git clone https://github.com/johhhhnny/keyflow.git && cd keyflow
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q
```

也可以走 `uv sync`（会用 `uv.lock` 锁定的版本）：

```bash
uv sync --extra dev --python 3.14
uv run pytest -q
```

### 环境要求

- Python `>= 3.13`（已在 `3.14.4` 验证）。
- 依赖全部默认装：`creator-studio-doc-format`、`uharfbuzz`、`fonttools`。
  - 字体度量不是「可选增强」：缺了会退回启发式宽度（每字符恒 0.52em），
    `text-anchor` 对齐与折行判断都变糙。CLI 启动时会显式告警，不会静默降级。
- **验收需要 macOS + Keynote**。非 macOS 能正常产出 `.keyx`，但打不开验收。
  Keynote 应用可能被改名，别按 `/Applications/Keynote.app` 找：

  ```bash
  mdfind "kMDItemCFBundleIdentifier == 'com.apple.Keynote'"
  ```

### 已验证的版本组合

| 组件 | 已验证 |
| --- | --- |
| Python | 3.13 / 3.14（CI 双版本） |
| creator-studio-doc-format | `>=0.1.0,<0.2.0` |
| ppt-master | 以 `svg_output/` + `notes/` 目录约定及 `data-pptx-*` 元数据为准 |
| 通用 SVG | 任意目录/单文件；复杂 CSS、滤镜、遮罩等暂不支持 |
| 验收环境 | macOS + Keynote（导入日志 warnings=0） |

## 让 agent 帮你装（复制粘贴即可）

不想自己敲命令的话，把下面整段发给你在用的 agent：

```text
请帮我安装 KeyFlow（把 ppt-master 的 SVG 产物转成 Keynote 原生可编辑 .keyx 的工具）。
严格按下面的步骤走，不要自己改命令，也不要跳过验证。

1. 前置检查：只需要 uv。
   如果没有 uv，先装它：brew install uv（或 curl -LsSf https://astral.sh/uv/install.sh | sh）。
   **不需要系统 Python**：uv 会自己下载受管的 Python 3.13/3.14，
   所以系统 python3 -V 显示 3.9 也不影响，别为此去装系统 Python。
   全程不要 sudo，不要往系统 Python 里装包。

2. 安装（依赖会隔离在 uv 自己的环境里）：
   uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
   如果提示命令已存在，加 --force 重装。

3. 验证版本：
   keyflow --version
   期望输出：keyflow 0.7.1

4. 拉一份源码做自检（放在 ~/tools/keyflow，别放 /tmp，因为下一步的技能要指向它）：
   git clone https://github.com/johhhhnny/keyflow.git ~/tools/keyflow
   （如果这个目录已经存在，改成 cd ~/tools/keyflow && git pull）
   keyflow ~/tools/keyflow/examples/minimal-deck -o /tmp/keyflow-check.keyx
   期望输出包含：slides=3 objects=17

5. 把技能挂到本机，让以后的你认得这个工具：
   mkdir -p ~/.hermes/skills/productivity
   ln -sfn ~/tools/keyflow/skills/keyflow ~/.hermes/skills/productivity/keyflow

6. 回报我三件事：装没装成、keyflow --version 的输出、示例自检的实际输出。
   任何一步失败，把完整报错原文贴给我，不要猜测修复、不要跳过验证后宣称成功。

补充说明：
- 我只在 macOS 上用；没有 Keynote 也能装能转换，但打不开验收。
- 装完之后，把我的 ppt-master 项目目录交给 keyflow 就能出 .keyx：
    keyflow <我的项目目录>
  产物在 <项目目录>/exports/ 下，用 Keynote 打开。
```

---

## 使用

```bash
# 1. 转换 ppt-master 项目目录（自动读取 svg_output/ 与 notes/）
keyflow /path/to/ppt_project
#    -> /path/to/ppt_project/exports/<项目名>.keyx

# 2. 指定输出路径
keyflow /path/to/ppt_project -o /path/to/output.keyx

# 3. 纯 SVG 目录或单个 SVG 文件
keyflow /path/to/svg_dir -o deck.keyx
keyflow /path/to/slide.svg -o slide.keyx
```

仓库里旧的 `scripts/svg_to_keyx.py` 保留为薄壳，直接 `python scripts/svg_to_keyx.py …`
仍然可用（内部转调 `svg2keyx.cli`）。

### 参数

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `-o`, `--out` | 指定输出 `.keyx` 路径 | 项目目录为 `exports/<name>.keyx` |
| `--version` | 打印版本并退出 | — |
| `--with-notes` / `--no-notes` | 是否嵌入 `notes/` 中的演讲者备注 | 开启 |
| `--native-charts-and-tables` / `--no-native-charts-and-tables` | 是否将带 JSON 元数据的图表/表格转为 Keynote 原生对象 | 开启 |

---

## 示例

`examples/minimal-deck/`：三页最小 deck，装完立刻能自检，不必先找一份真实稿件。

```bash
keyflow examples/minimal-deck -o /tmp/example.keyx
# slides=3 objects=17 -> /tmp/example.keyx
```

| 页 | 演示 |
|---|---|
| 01_cover | 渐变背景 → `Slide.background`、左侧色条、两行主标题 |
| 02_chart | `<g data-pptx-replace-with="chart">` + JSON 元数据 → **原生可编辑图表** |
| 03_summary | 文字卡片 + `<tspan>` 局部加粗变色 |

目录结构与 ppt-master 项目一致（`svg_output/` + `notes/`），`notes/` 会被嵌成演讲者备注。

---

## 作为 agent 技能安装

仓库自带技能定义 `skills/keyflow/SKILL.md`（含 `required_commands: [keyflow]`——
agent 发现命令缺失时就知道要先装）。把它放进 agent 的技能目录即可：

```bash
ln -s "$(pwd)/skills/keyflow" ~/.hermes/skills/productivity/keyflow
```

技能里带安装命令、用法、验收方法和已知边界。

---

## 验证与验收

**只有 macOS + Keynote 能验收**。打开产物后看导入日志——`warnings` 非零意味着
有对象被静默丢弃：

```bash
log show --predicate 'process == "Keynote"' --last 60s --style compact | grep "Argo import: finished"
# 目标：warnings=0, invalidValuesDropped=false
```

当前实测：

| 输入 | 产出 | Keynote 导入 |
|---|---|---|
| 31 页研报 deck | 910 对象，57 KB | `warnings=0` |
| 16 页研报 deck | 689 对象，38 KB | `warnings=0` |
| 示例三页 | 17 对象，3 KB | `warnings=0` |
| 测试套件 | 8 用例 | 全通过 |

---

## 项目结构

```text
keyflow/
├── pyproject.toml            # 打包元数据与依赖（单一事实来源）
├── uv.lock                   # 锁定依赖版本
├── LICENSE                   # Apache-2.0
├── docs/assets/              # README 流程图等素材
├── README.md
├── .github/workflows/test.yml# macOS CI：3.13/3.14 + 示例冒烟 + uv tool 安装冒烟
├── examples/minimal-deck/    # 三页示例，装完自检用
├── skills/keyflow/SKILL.md   # agent 技能定义
├── requirements.txt          # 薄壳：-e .
├── requirements-dev.txt      # 薄壳：-e .[dev]
├── scripts/
│   ├── svg_to_keyx.py        # 历史入口（薄壳，转调 svg2keyx.cli）
│   └── svg2keyx/
│       ├── __init__.py       # 公开 API：convert_deck / convert_page / ConvertContext
│       ├── cli.py            # keyflow 命令实现（--version、字体度量缺失告警）
│       ├── context.py        # 单次导出隔离上下文（资源池与告警）
│       ├── converter.py      # 页面与整套文稿转换主流程
│       ├── native_data.py    # 原生 Table / Chart JSON 转换
│       ├── notes.py          # 演讲者备注发现与 Markdown 清理
│       ├── paint.py          # 颜色、渐变、虚线、图片资源与 pattern
│       ├── fonts.py          # 字体发现、基线标定、uharfbuzz 字宽测量
│       ├── svgpath.py        # SVG path 分词、规范化与紧包围盒计算
│       ├── text.py           # 文本框、基线标定与 tspan 拆行
│       └── transforms.py     # 2D 仿射矩阵解析与组合
└── tests/
    └── test_svg_to_keyx.py   # 单元测试与端到端 .keyx 校验
```

---

## 运行测试

```bash
uv run pytest -q          # 与 CI 一致
# 或
.venv/bin/python -m pytest tests/ -q
```

CI 只在 **macOS** 上跑：正确性依赖系统字体与 Keynote 行为，字体用例在 Linux 上必红。

---

## 远期规划

- **`.keyx` → HTML 预览（无需 Keynote）**：现在验证要开 Keynote、等窗口、截图、
  归一化，单页约 40 秒且窗口/浮层/权限都脆。一个纯标准库渲染器能把自查压到毫秒级。
  - 定位要说清：它画的是 `.keyx` 里**有什么**，不是 Keynote **会画成什么样**——
    字体回退、文本内边距、基线偏移只有 Keynote 能验证。所以它当第一道筛子，
    最终验收仍回 Keynote。
  - **不要直接搬 `keyx-preview` 技能里的 `scripts/keyx2html.py`**：实测用它渲染
    一份 31 页研报，698 个文本框全空、颜色全 `none`、字号全落默认 24、背景全兜底色。
    它假定 storyboard 编译器的输出结构，我们不同：文字在 `run.string` 而非
    `text.string`，样式在 `run.style` 而非 `paragraph_properties`，背景是内联
    `Slide.background.standard` 而非 presets 引用。
  - 可复用的只有三小块：`rgba()` 的两种颜色包装兼容、`DASH` 映射、HTML 骨架。
    其余要按我们的结构重写：run 级样式、`text-anchor`、按标定基线公式排版、
    `Data/` 里的 indirect 图片、原生 `Table`/`Chart`。
  - 验收标准：与 Chrome 渲染的 SVG 真值对比，单页 diff 应 < 2%；超过就说明
    基线或 run 样式映射有问题（这也能反查转换器本身）。
- 动画与转场配置支持（`animations.json`）。
  注意 `.keyx` **没有** transition 字段，能做的是把「哪几页成组、用什么转场」
  写成配置供 Keynote 手工套用，或走 Keynote 的 MCP（macOS 27+ / Apple silicon）。
- 旁白音频嵌入（`.keyx` 有 `movie`/`audio` 对象，可以真正落地）。
- ~~将静态页面转换成适合 Magic Move（神奇移动）的连续帧~~ **暂缓**（用户要求回退，
  已 revert）。重新开工时要注意两条硬约束：`identifier` 必须**全文档唯一**
  （validator 强制），所以跨页「同一个对象」只能靠 Keynote 自己的启发式配对，
  而不是靠 identifier；`depth` 决定导航器缩进，可用于把一组帧折成一条。

---

## 许可

Apache-2.0（与上游 `creator-studio-doc-format` 一致），见 `LICENSE`。
