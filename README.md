# KeyFlow — SVG 直转原生 Keynote（`.keyx`）

中文 | [English](README.en.md)

**把 SVG 演示稿变成能在 Keynote 里直接编辑的原生文件，不用再绕道 PPTX。**

[![test](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml/badge.svg)](https://github.com/johhhhnny/keyflow/actions/workflows/test.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue.svg)](pyproject.toml)

![KeyFlow 流程：SVG 演示稿 → keyflow → 原生 .keyx](docs/assets/pipeline.svg)

转换出来的不是一张贴图：**文字可以改、图表和表格可以在 Keynote 里编辑数据、
演讲者备注会保留**，还能用 `--magic-move` 把入场动画
展开成神奇移动帧（见下）。输入可以是 [ppt-master](https://github.com/hugohe3/ppt-master)
生成的项目，也可以是其他工具产出的 SVG 文件——ppt-master 输入经过深度优化，
保真度最高。

## 适合谁

- 用 ppt-master（或别的 AI 工具）生成了演示稿，但最后要在 **Keynote** 里讲、改的人
- 拿到一份 SVG 版幻灯片，不想先转 PPTX 再导入 Keynote、忍受格式跑偏的人
- 希望 AI 生成的稿子交付后还能自己动手改字、改数字的人

## 快速开始：把话发给你的 agent

KeyFlow 是为 agent 时代设计的使用方式——你不用敲命令，
安装和使用各有一段话，发给你的 agent（Claude Code、Codex、Hermes 等）即可。

**第一步，安装**（只需一次）：

```text
请帮我安装 KeyFlow（把 SVG 演示转成 Keynote 原生可编辑 .keyx 的工具）：
用 uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg 安装，
装完运行 keyflow --version 验证，并把实际输出报给我；失败时贴完整报错，不要跳过验证。
```

**第二步，使用**（每次转换发这一段）：

```text
请用 keyflow 把 <我的项目目录> 转成 Keynote 的 .keyx 文件，
告诉我产物路径和转换结果（页数、对象数）；失败时贴完整报错。
```

把 `<我的项目目录>` 换成你的 ppt-master 项目或 SVG 目录即可。
转换完成后，用 Keynote 打开产物就能直接编辑。

## 进阶：命令行用法

想自己动手的话，KeyFlow 也是一个普通的命令行工具。

**安装**（需要先有 [uv](https://docs.astral.sh/uv/)，不碰系统 Python）：

```bash
uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
keyflow --version    # keyflow 0.9.0
```

**转换**：

```bash
# ppt-master 项目目录：自动读取 svg_output/ 与 notes/，
# 图表/表格转成原生对象，备注自动嵌入；产物在项目 exports/ 下
keyflow /path/to/ppt_project

# 任意 SVG 目录，或单个 SVG 文件
keyflow /path/to/svg_dir -o deck.keyx
keyflow /path/to/slide.svg -o slide.keyx
```

常用选项：

| 选项 | 作用 |
| --- | --- |
| `-o 输出路径` | 指定生成的 `.keyx` 放哪（默认在项目 `exports/` 下） |
| `--no-notes` | 不嵌入演讲者备注 |
| `--no-native-charts-and-tables` | 图表/表格不转原生对象，保留为矢量图形 |
| `--magic-move` | 把每页展开成神奇移动动画帧（见下） |

## 动画：--magic-move 神奇移动

`.keyx` 格式本身不带转场和构件动画，所以 keyflow 把动画展开成帧：加 `--magic-move` 后，每页按顶层分组逐帧揭示（背景、页眉页脚等常驻组从首帧就在，内容组逐帧入场），备注放在首帧，后续帧在导航器里是首帧的子页。

```bash
keyflow /path/to/ppt_project --magic-move
```

在 Keynote 里打开后：左侧全选所有页面 → 右侧「动画」→ 添加转场 →「神奇移动」，并勾选「使不匹配的对象渐变」，放映即有逐组入场动画。`--magic-move-style` 默认 `auto`：标题/图表类分组只淡入，卡片/步骤类上浮淡入，未知语义分组默认只淡入；显式指定 `fade` 或 `rise` 则全页统一。`--magic-move-max-frames N` 限制单页帧数（默认 12，整份上限 200 页）。

分组约定（决定揭示质量）：每个叙述单元做成一个带描述性 id 的顶层 `<g>`（如 `card-1`、`chart-main`、`takeaway`），标题与步骤分开成组；背景/页眉/页脚/装饰用 `header`、`footer`、`bg`、`decor` 等 id 或 `data-pptx-layer` 标记，会被识别为常驻。项目根若有 ppt-master 的 `animations.json`，keyflow 会按其中的 `order` / `effect: none`（常驻）/ `with-previous` 编排揭示：带 `delay` 的错峰单元逐帧揭示，`delay: 0` 的同节拍单元同帧出现。

效果对齐 ppt-master 在 PPTX 里的入场编排：逐组揭示、错峰节拍、标题淡入、
卡片上浮。注意代价与边界：页数会膨胀（每页变成多帧），改一处内容要改多帧，
适合定稿后生成动画版；原生图表/表格整组入场，不做数据补间；
SVG 自带的 SMIL 动画暂不采样（`--magic-move=smil` 未实现）。

## 效果怎么样

实测记录（Keynote 打开时导入日志 `warnings=0`，即没有对象被丢弃）：

| 输入 | 结果 |
| --- | --- |
| 31 页研报演示稿 | 910 个原生对象，文件 57 KB |
| 16 页研报演示稿 | 689 个原生对象，文件 38 KB |
| 仓库自带三页示例 | 17 个对象，文件 3 KB |

下面这套介绍 keyflow 的演示稿本身就是这样做出来的：ppt-master 生成 SVG、keyflow 转换、Keynote 实机导出。文字、图表都是原生对象，图表双击就能改数据。

![直达 Keynote：SVG 演示稿变成原生可编辑文件](docs/assets/keynote-cover.jpg)

![不是贴图：改字、改数、备注都保留](docs/assets/keynote-editable.jpg)

![零丢弃：910 个原生对象，warnings = 0](docs/assets/keynote-chart.jpg)

仓库里有三页最小示例，装完可以立刻自检：

```bash
keyflow examples/minimal-deck -o /tmp/example.keyx
# slides=3 objects=17
```

## 已知边界

先说清，免得用的时候踩坑：

- **验收需要 macOS + Keynote**。在其他系统上也能生成 `.keyx`，但打不开检查。
- **动画靠神奇移动曲线实现**。`.keyx` 格式本身不表达转场和构件动画，
  `--magic-move` 把入场时序展开成帧页，你在 Keynote 里全选页面加一次
  「神奇移动」即可（见上）；不加这个选项时，产物是静态页。元素旋转以
  原生角度输出，可按角度编辑，神奇移动也能平滑补间旋转与圆角缩放。
- **复杂 SVG 效果暂不支持**：滤镜、遮罩、CSS 类样式等可能被跳过。
  ppt-master 产出的 SVG 不受影响；其他来源的稿子转换后建议逐页扫一眼。
- **字体**：文字位置按真实字体度量排版，中文默认苹方；稿子里用了本机没有的
  字体时，位置可能有轻微偏移。
- **图片只嵌项目目录内的**：SVG 引用了项目目录之外的图片时，默认跳过并在
  转换报告里报出来，防止来路不明的稿子把本机其他文件嵌进 `.keyx`；
  确实需要时加 `--allow-external-images` 放行。含 ENTITY 实体声明的 SVG
  会被直接拒绝（防实体膨胀）。

## 常见问题

**生成的 .keyx 和 Keynote 原生文件有什么区别？**
`.keyx` 是 Apple 官方的 Keynote 交换格式，Keynote 直接打开、编辑、另存，
和原生文件没有使用上的区别。

**图表转过去之后还能改数据吗？**
能。ppt-master 稿子里带数据的图表/表格会转成 Keynote 原生图表/表格，
双击就能改数据。个别复杂图表为了保住外观会保留为矢量图形，
那种就不能改数据了（加 `--no-native-charts-and-tables` 可以全部保留矢量）。

**我的 SVG 不是 ppt-master 生成的，能用吗？**
能，任意 SVG 目录或单文件都可以。只是 ppt-master 输入有专门优化
（原生图表、备注、背景合成），其他来源按通用规则转换，复杂效果可能打折。

**转换报错了怎么办？**
报错是两行人话：`error:` 说出了什么事，`hint:` 说怎么修，照着改就行
（退出码 2 是输入问题，1 是 `--strict` 有警告或内部错误）。
要报 bug 时加 `--verbose`，把完整 traceback 一起贴上。

**需要什么环境？**
Python 3.13 以上（uv 会自动准备，不用自己装）；看效果需要 macOS + Keynote。

---

<details>
<summary><b>开发者信息</b>（实现细节、项目结构、测试与路线图）</summary>

### 实现要点

- 基于 Apple 官方 `creator-studio-doc-format` 直接构建文档，保存前跑官方
  `validate_document` 校验；跳过 PPTX 中转。
- SVG path 规范化（`H/V/S/T/Q/A` → 绝对 `M/L/C/Z`）+ 贝塞尔极值解析求
  紧包围盒，避免曲线被拉伸变形；完整仿射变换传播（translate/scale/rotate/
  skew/matrix）、`<use>` 展开、`<clipPath>` 图片裁剪。
- 文字排版在真机 Keynote 上标定：HarfBuzz 量真实字宽、基线系数定位、
  CSS 字体栈与语义回退、`<tspan>` 样式继承与多行拆行。
- 满版背景层合成进 `Slide.background`；图片按内容 SHA-1 去重；
  演讲者备注按 ppt-master 约定发现（`notes/<stem>.md` → `notes/slideNN.md`
  → `notes/total.md`）。
- 原生图表/表格：识别 `<g data-pptx-replace-with="table|chart">` 的 JSON
  元数据映射为原生对象，支持柱状/条形/堆叠/折线/面积/饼图/环形/散点，
  不支持的类型回退为 SVG 图形子树。

### 已验证的版本组合

| 组件 | 已验证 |
| --- | --- |
| Python | 3.13 / 3.14（CI 双版本） |
| creator-studio-doc-format | `>=0.1.0,<0.2.0` |
| ppt-master | 以 `svg_output/` + `notes/` 目录约定及 `data-pptx-*` 元数据为准 |
| 通用 SVG | 任意目录/单文件；复杂 CSS、滤镜、遮罩等暂不支持 |
| 验收环境 | macOS + Keynote（导入日志 warnings=0） |

### 开发

```bash
git clone https://github.com/johhhhnny/keyflow.git && cd keyflow
uv sync --extra dev --python 3.14
uv run pytest -q   # 47 个用例；CI 只在 macOS 上跑（依赖系统字体与 Keynote 行为）
```

旧入口 `scripts/svg_to_keyx.py` 保留为薄壳，内部转调 `svg2keyx.cli`。

### 项目结构

```text
keyflow/
├── pyproject.toml            # 打包元数据与依赖（单一事实来源）
├── uv.lock                   # 锁定依赖版本
├── LICENSE                   # Apache-2.0
├── docs/assets/              # README 流程图等素材
├── README.md                 # 中文说明
├── README.en.md              # 英文说明
├── .github/workflows/test.yml# macOS CI：3.13/3.14 + 示例冒烟 + 安装冒烟
├── examples/minimal-deck/    # 三页示例，装完自检用
├── skills/keyflow/SKILL.md   # agent 技能定义
├── requirements.txt          # 薄壳：-e .
├── requirements-dev.txt      # 薄壳：-e .[dev]
├── scripts/
│   ├── svg_to_keyx.py        # 历史入口（薄壳）
│   └── svg2keyx/
│       ├── cli.py            # keyflow 命令
│       ├── converter.py      # 页面与整套文稿转换主流程
│       ├── native_data.py    # 原生 Table / Chart 转换
│       ├── notes.py          # 演讲者备注
│       ├── paint.py          # 颜色、渐变、图片资源
│       ├── fonts.py          # 字体发现与度量
│       ├── svgpath.py        # path 规范化与紧包围盒
│       ├── text.py           # 文本框与基线标定
│       └── transforms.py     # 仿射矩阵
└── tests/                    # 单元测试与端到端校验
```

### 作为 agent 技能安装

仓库自带技能定义 `skills/keyflow/SKILL.md`（含 `required_commands: [keyflow]`），
放进 agent 的技能目录即可：

```bash
ln -s "$(pwd)/skills/keyflow" ~/.hermes/skills/productivity/keyflow
```

### 验证方法

打开产物后看 Keynote 导入日志，`warnings` 非零意味着有对象被静默丢弃：

```bash
log show --predicate 'process == "Keynote"' --last 60s --style compact | grep "Argo import: finished"
# 目标：warnings=0, invalidValuesDropped=false
```

### 路线图

- `.keyx` → HTML 预览（无需 Keynote 的快速自查；只画文件里有什么，
  最终验收仍回 Keynote）
- SMIL 动画采样（`--magic-move=smil`：带 SMIL 的 SVG 按时序采样成帧）
- 旁白音频嵌入（`.keyx` 有 audio 对象）

</details>

## 许可

Apache-2.0（与上游 `creator-studio-doc-format` 一致），见 `LICENSE`。
