# KeyFlow

[English](README.md) | 简体中文

> **让 KeyFlow 帮你的文字讲故事。KeyFlow 是一个用视觉语言把你的文字变成步步展开的精美 Keynote 的工具。**

大多数演示文稿工具只是把大段大段的文章段落放进项目符号列表，既不便于演讲，也难以突出逻辑重点。**KeyFlow 采用另一种方式——用清晰简洁的视觉结构与逐步展开的节奏来呈现内容**：

- **画布保持简洁**：卡片通常只保留 1–4 个字的关键词，背景说明、完整句子与原文细节全部放进 Keynote 的演讲者备注。
- **步步展开不跳变**：节点和连线随讲解节奏逐页呈现，模块支持原地展开为虚线网格；已出现的元素坐标全程保持固定。
- **全局流程常驻导航**：多章节讲解支持在顶部常驻一条主流程条，自动用橙色高亮当前章节，避免切入细节后丢失上下文。
- **直接生成原生 `.keyx`**：无需通过 GUI 脚本模拟点击拼图，编译产物就是标准 Apple Keynote 文稿，可随时打开调整文案、布局或动画。

---

## 效果预览

### 配合 Keynote「神奇移动」效果

KeyFlow 生成的每页幻灯片都基于同一套锁定坐标与开放路径图形。在 Keynote 中打开 `.keyx` 后，只需全选幻灯片并添加「**神奇移动（Magic Move）**」动画效果，即可直接获得元素步步长出的演示效果：

<p align="center">
  <img src="docs/images/keyflow_readme_v5.gif" alt="KeyFlow 配合 Keynote 神奇移动效果演示" width="100%" />
</p>

### 步进拆帧与坐标锁定

下面 4 页来自同一个场景的连续展开——可以看到**已经出现的元素坐标全程锁定**，新节点、连线与正反弧线按节奏一步步长出来：

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/preview_step1.jpg" alt="Step 1：起点卡片落位" width="100%" />
      <br />
      <sub><b>Step 1</b> · 起点卡片（<code>全量草稿</code>）先行落位在固定坐标</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/preview_step2.jpg" alt="Step 2：主轴向后生长" width="100%" />
      <br />
      <sub><b>Step 2</b> · 主轴向右逐步生长（<code>结构校验</code> → <code>渐进拆帧</code>），旧框不动</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/preview_step3.jpg" alt="Step 3：回退弧线聚焦强调" width="100%" />
      <br />
      <sub><b>Step 3</b> · 下方回退弧线（<code>校验失败修正</code>）聚焦高亮</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/preview_step4.jpg" alt="Step 4：完整状态流转全貌" width="100%" />
      <br />
      <sub><b>Step 4</b> · 全量图落成（主干链路、下方回退弧与上方跳跃弧线）</sub>
    </td>
  </tr>
</table>

---

## 使用方式

### 方式一：由 AI 助手自动完成（推荐）

只需把下面这段话直接复制发送给你的 AI 助手（Antigravity、Codex、Cursor、Harness 等），让它帮你自动装好环境和工具：

```text
请帮我安装并配置 KeyFlow（仓库地址：https://github.com/johhhhnny/keyflow.git）：
1. 将仓库克隆到本地合适目录，并使用 `uv sync` 初始化运行环境（如果本机还没有 `uv`，请先帮我安装）；
2. 为你当前客户端配置好 KeyFlow 的 MCP 服务（stdio 命令：`uv run --directory <本地KeyFlow路径> keyflow-mcp`）；
3. 安装本项目的 Agent Skill（位于 `<本地KeyFlow路径>/skills/keyflow/`）；
4. 完成后顺便运行一次内置示例，确认能够正常生成 `.keyx` 文件。
```

KeyFlow 自带 **Agent Skill**（[skills/keyflow/SKILL.md](skills/keyflow/SKILL.md)）与 **MCP 服务**（`keyflow-mcp`）。装好之后，只需将长文、分析报告或任何 Markdown 文档交给 AI 助手，即可自动完成结构提取、自动拆帧、`.keyx` 编译与预览导出。

**MCP 客户端配置示例（stdio）：**

```json
{
  "mcpServers": {
    "keyflow": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/KeyFlow", "keyflow-mcp"]
    }
  }
}
```

提供的 MCP 工具包括：
- `extract_outline`：从 Markdown 文档中提取语义种子与 Mermaid 源关系，不替 Agent 选择视觉对象
- `pace_storyboard`：将 Stage 1 完整结构图自动拆解为逐页讲解的分镜序列
- `validate_storyboard`：校验分镜结构与节点引用，并检查卡片文字密度是否过高
- `audit_storyboard`：运行视觉自检（越界、碰撞、跨帧坐标锁定、缩紧/溢出风险）并输出结构化修改建议
- `compile_keyx`：编译生成 `.keyx` 文稿，并在返回中附带视觉自检摘要与重点 `review_pngs` 抽检清单
- `preview_keyx`：将已生成的 `.keyx` 导出为逐页 PNG 图片
- `list_palettes`（别名 `list_themes`）：列出可用的内置调色板
- `list_styles`：列出设计系统——字号阶梯、密度上限、允许原语、蓝图与默认调色板
- `assets_report`：盘点 deck 的图片并报告缺图、哈希漂移、生成图无 prompt、未登记文件与分辨率不足
- `compile_sample`：只编前 N 页或指定页（`"slides": "2,5,9"`），让整册开工前先看样张
- `verify_deck`：整册编译 + `contact.html` 联系表，报告空页、无法渲染的类型、过小字号与图片问题

### 方式二：两阶段命令行工作流

如果你希望亲自把控全局，掌握每个环节，甚至不畏惧手写繁琐的逐帧状态，可以采用“先定完整结构，再自动拆帧”的两步工作流：

1. **提取 Stage 1 语义种子（`--stage1`）**
   ```bash
   uv run keyflow outline -i path/to/article.md --stage1 -o stage1.json
   ```
   这一步只提取叙事结构与来源关系，不替 Agent 选择卡片或其他视觉对象。生成的画布场景可能暂时没有 `objects`；应由 Agent 根据论点选择明确的视觉原语后再进入分页与编译。

2. **自动拆解演示节奏（`pace`）**
   ```bash
   uv run keyflow pace -i stage1.json -o storyboard.json --density standard
   ```
   `--density` 支持 `standard`（逐步展开）与 `compact`（紧凑节奏）；若需按规则重新拆分已有手写帧的剧本，可加上 `--overwrite`。

3. **校验、视觉自检并编译为 `.keyx`**
   ```bash
   uv run keyflow validate -i storyboard.json
   uv run keyflow audit -i storyboard.json --strict
   uv run keyflow compile -i storyboard.json -o out/Presentation.keyx --palette slate_dark --fail-on-audit
   ```
   *(若无需人工干预拆帧结果，也可以把第 1 步修改好的 `stage1.json` 直接传给 `compile`，编译前会自动完成拆帧)*

**其他常用命令：**
- `uv run keyflow palettes`：查看内置调色板（别名 `keyflow themes`）
- `uv run keyflow preview -i out/Presentation.keyx -o out/png`：单独为已有 `.keyx` 导出 PNG 预览

### 环境要求

- **Python 3.13+**（推荐使用 [uv](https://docs.astral.sh/uv/) 自动管理运行环境与依赖）
- **Apple Keynote**（用于打开生成的 `.keyx` 文稿；也可用于一键导出每页 PNG 预览图）

### 运行内置示例

仓库内置了 6 份不同复杂度的示例剧本，可直接编译查看成片效果：

```bash
# 示例 1：极简 6 页概念讲解（Stage 1 全量图直编）
uv run keyflow compile -i examples/agent_skill_stage1.json -o out/AgentSkill.keyx

# 示例 2：大模型采样原理（顶部常驻导航 + 参数对照表 + 分段比例数轴）
uv run keyflow compile -i examples/llm_sampling_stage1.json -o out/LLM_Sampling.keyx

# 示例 3：自由组合画布（渐进矢量柱状图 + 原生表格 + 逐节点内嵌流程图）
uv run keyflow compile -i examples/freeform_canvas_stage1.json -o out/FreeformCanvas.keyx
```

加上 `--preview-dir`，可在编译的同时调用 Keynote 自动导出逐页 PNG 预览图：

```bash
uv run keyflow compile -i examples/llm_sampling_stage1.json -o out/LLM_Sampling.keyx --preview-dir out/preview
```

<details>
<summary>查看全部 2 份内置示例</summary>

- [examples/freeform_canvas_stage1.json](examples/freeform_canvas_stage1.json) — 自由画布综合示例：自定义 `palette`、纯矢量渐进柱状图、原生表格与环图，按 step 逐层揭示
- [examples/equity_valuation_bespoke_stage1.json](examples/equity_valuation_bespoke_stage1.json) — 研究报告风格画布页：价格缺口仪表盘、TTM 瀑布图、锁定坐标轴的 DCF 衰减曲线

</details>

---

## 演示设计原则

KeyFlow 的版式与分页规则围绕以下几个实际体验问题而定：

1. **画面做减法，详细解释放进备注**
   观众很难一边阅读大段文字一边听演讲。因此 KeyFlow 将卡片正文控制在 1–4 个词以内，只保留结构与数字锚点；完整的背景阐述、约束条件与具体细节全部写入 Keynote 的演讲者备注，兼顾台前演示与会后阅读。
2. **逐页增量展开，旧元素位置不变**
   复杂的脉络或流程不应一上来就全盘呈现，也不该在翻页时让已有元素突然位移。KeyFlow 先展示核心骨架，再逐项生长分支，或将单个模块原地展开为虚线框子组；整组讲解过程中所有已出现卡片的坐标始终锁定。
3. **深入细节时保留全局主线**
   长篇内容讲到局部数据、公式推导或细分环节时，听众容易失去方向感。可在细节页顶部用一行窄 `card` 重现流程图，并用 `accent` 变体高亮当前环节。
4. **按信息逻辑匹配专门版式**
   因果与分支使用拓扑流程图，占比与构成使用比例数轴，多组数值对比使用带趋势符的对照表，前后演变使用叠层演进图。选对图形载体本身就能省去大量口头铺垫。
5. **天生契合 Keynote 神奇移动（Magic Move）**
   虽然 `.keyx` 1.0 格式暂不包含过场动画字段，KeyFlow 从构图机制上刻意为神奇移动铺好了路：同元素跨页保持坐标与文案严格一致；在 Keynote 中打开后全选（`Cmd + A`）启用神奇移动，即可零成本把静态分镜变成连贯动画。

---

## 视觉体裁与定制

### 自由画布（唯一的场景版式）

每个场景都是画布：声明 `grid`（默认 12 栏），切成互不重叠的 `regions`（`stack` / `row` / `grid`），把带类型的对象
放进去；或用 `geometry` / `anchor` 直接给坐标。坐标由 KeyFlow 求解并在各渐进帧之间锁定。

- **7 类对象**：`card`、`callout`、`textbox`、`shape`（`rounded_rect` / `rect` / `ellipse` / `pill` 或归一化
  `svg_path`）、`chart`（13 种图表，含 `waterfall`）、`table`（原生 `.keyx` 表格）、`image`（PNG/JPEG/WebP/GIF，
  以 Base64 内嵌进 `.keyx`，编译产物仍是单文件）。
- **`image.fit`**：`fill` 铺满并裁切溢出（走原生 mask）、`fit` 在框内等比留白、`stretch` 拉伸。图片与九种原生图表
  都会在 `keyflow preview --html` 里渲染出来，没有 Keynote 也能审稿：柱状图带数值标签、数值轴按 1/2/2.5/5×10ⁿ 分档打刻度，`unit` 会作为数值轴标题印在轴下（与 Keynote 一致）。`src` 是相对
  剧本 JSON 的路径（或 `--asset-root` / MCP `input_path` 所在目录），也可以直接给
  `data:image/...;base64,...` —— 生成式图片走这条。
- **合并单元格（`merges`）**：`table.merges` 接受 `[{row, col, row_span?, col_span?}, …]`，其中 row `0` 是表头行。
  合并区只保留左上角内容，其余单元格自动置空（与 Keynote 自身规则一致）。
- **段落内富文本（`runs`）**：`textbox` 可以用 `runs: [{text, bold?, color_hex?, font_size?}, …]` 代替纯
  `text`。未写的字段继承文本框自身样式，审计仍按拼合后的完整文本估算溢出。适合只强调半句——
  `3.5×`、产品名、警示语——而不打断整行排布。
- **用 `parent` 表达嵌套**：对象可写 `parent: "<object id>"` 表示画在容器内部——任何可绘制对象都能当容器，
  图注挂在图片上也算。子对象自动比父容器高一层；文本框整体压在图片范围内时按"图上文字"处理，不判重叠。
- **阴影与倒影**：`card`、`callout`、`shape`、`textbox`、`image` 都支持 `shadow: true` /
  `{radius, offset, opacity, angle, color_hex}` 与 `reflection: true` / `{opacity, fade}`。`shadow: false` 关闭主题的
  `elevation_shadow`，不写则继承。表格与图表在 `.keyx` 格式里没有阴影字段，写在这两者上会给出警告而不是静默忽略。
- **是否成组由帧决定（`grouping`）**：`parent` 只表达结构关系；这一帧要不要合成一个原生 `Group` 由帧上的
  `grouping` 控制。`"auto"`（默认）在**全部成员**都可见时合成组，之前保持平铺；`"grouped"` 强制成组，缺成员
  直接校验失败；`"split"` 强制平铺——用于需要把组合拆开、让某个子对象单独出现或移动的帧。
- **细线可用**：`shape` 的宽高下限是 `0.001`（≈1pt），分隔线、刻度、下划线按真实厚度画，不再被抬成 20pt 的色块。
- **坐标口径**：`geometry` 是相对场景**安全区**归一化的（1920pt 宽幻灯片中 x 覆盖 80..1840pt；y 覆盖标题带
  以下到底边上方 72pt）。要精确复刻手工排的版式，应除以安全区的宽高，而不是幻灯片尺寸。
- **渐进揭示**来自对象的 `step`，以及对象自身的揭示规则：`chart.reveal`（`whole` / `by_series` /
  `by_category`）与 `table.reveal`（`whole` / `by_row` / `by_column`）。
- **图表双路径（`render_mode`: `auto` | `vector` | `native`）**：默认 `auto` 下，静态全量图表编译为可编辑原生
  Keynote `Chart`；渐进图表与瀑布图编译为纯 `Shape` + `Textbox` 矢量并预锁系列槽位，柱宽在「神奇移动」中不跳变。
- **自定义 palette 与 story_model**：任意画布场景都可使用色彩 token（自动明暗文字对比）与可选的证据/口径审计。

十种预设版式（`horizontal_flow`、`vertical_flow`、`comparison`、`hub_spoke`、`flow_dag`、
`architecture_evolution`、`sequence_timeline`、`metrics_cards`、`proportion_bar`、`comparison_matrix`）已在
0.4.0 移除；声明它们的旧剧本会在校验阶段报错并给出迁移提示。

### 样张先行与整册复核

写完十几页再翻车，返工成本最高。KeyFlow 把评审拆成两步：

```bash
uv run keyflow sample -i deck.json -n 3 -o out/sample   # 只编前 3 页（按幻灯片计，不是按场景）
uv run keyflow verify -i deck.json -o out/verify       # 整册编译 + 缩略图联系表 + 逐页体检
```

`sample` 按**幻灯片**计数（拆帧会把一个场景展开成多页），产出 `sample.keyx` 与 `sample.html`，一页就能看出风格、字号、密度对不对。

要看的不是前几页，而是指定的几页，就点名：

```bash
uv run keyflow sample -i deck.json --slides 2,5,9 -o out/pick   # 只编第 2、5、9 页
```

`--slides` 优先于 `-n`；页码按整册的幻灯片顺序（1 起），超出范围会直接报 `slide 9 out of range; this deck has 3 slides`，不会编出一份缺页的样本。返回的 JSON 里 `selected` 是实际选中的页码，`slides` / `of_slides` 是选中数与总数。

`verify` 产出三样东西：

| 文件 | 用途 |
|---|---|
| `deck.keyx` | 完整编译产物 |
| `deck.html` | 逐页预览 |
| `contact.html` | **全部页面缩略图排在一页**，一眼看整体节奏 |

同时输出逐页报告（JSON）：空页、没有文本框、预览渲染不了的对象、小于 14pt 的字号。发现问题时 `verify` 返回非 0，可以直接挂进 CI。

加 `--vision` 会把每页栅格化成 PNG（Chrome/Chromium 无头模式），并写出 `slides/vision.json` 与 `vision.md`——一份给视觉能力的清单。

**谁来看图**（按顺序降级，并说明用了哪一级）：

1. **模型自带视觉** → 直接读 `slides/slide_XX.png`，按 `vision.json` 里的清单逐条回答；
2. **agent 提供视觉工具** → 逐张交给它，不要一次塞十几张再编造逐页结论；
3. **两者都没有** → 让用户打开 `contact.html` 自己看，或明确说明这一步跳过了——**不能声称做过没做过的视觉检查**。

`--vision` 需要 Chrome/Chromium 无头模式（本机已装则自动使用；也可用 `KEYFLOW_CHROME` 指定路径）。找不到时报告里 `"rasterizer": null`，此时把用户引到 `contact.html`，不要静默跳过。

### 设计系统：`style`

两层，两个问题。**`palette`（调色板）**只回答"用哪套颜色和字族"——32 个绘制 token，完全不涉及构图。**`style`（风格）**回答"这份稿子长什么样"——允许哪些字号、一页最多放多少对象、这套视觉方向承载哪些原语，以及几个可以直接套用的构图。所以设计选择只有 `style` 一个；`palette` 是它起始的颜料，可以在整册或单页覆盖。

```json
{ "title": "Q3 复盘", "style": "slate_dark", "scenes": [/* … */] }
```

内置九套：`slate_dark`（深色技术/数据）、`paper_light`（浅色文档/研究）、`midnight_indigo`（深靛蓝叙事），以及从 [codex-ppt-skill](https://github.com/ningzimu/codex-ppt-skill)（MIT）的 12 个参考风格中移植的 6 套——`clean_professional`（清爽专业）、`mckinsey`（咨询）、`academic_defense`（科研答辩）、`data_dashboard`（数据仪表盘）、`teaching_courseware`（教学课件）、`party_red`（党政红）。移植的是调色与禁忌，字号阶梯、密度与构图按编译器口径重写；未移植的 6 套（手绘、插画、纸感类）及理由见 [`keyflow/styles/README.md`](keyflow/styles/README.md)。每套包含：

- **`type_scale`**：唯一允许的字号阶梯，例如 `92, 58, 40, 28, 22, 18`。
- **`density`**：`max_objects`（一页对象上限）、`max_cards`（卡片上限）、`hero_max_objects` / `hero_font_size`（全幅主张页的独立配额）。
- **`allowed_kinds`**：这套风格承载的原语白名单（例如 `paper_light` 不含 `callout`）。
- **`blueprints`**：可复用的构图，例如 `hero_statement`（主张＋强调线＋数字锚点）、`split_evidence`（左论点右证据）、`three_up`、`image_hero`，以及每套风格各有的签名构图（`exhibit`、`side_rail`、`method_flow`、`hero_metric`、`pull_quote`、`banner_opener`）。
- **`typography`**：`line_spacing`（行距倍数）、`title_tracking` / `body_tracking`（字距，负值收紧）、`title_font`。文本框与 run 都可以用 `tracking` / `line_spacing` / `italic` / `font_name` 单独覆盖——风格之间的差别因此不止于配色。

声明 `style` 后，`palette` 自动继承该风格默认的调色板（显式写 `palette` 则以显式值为准，可写名字，也可写 `{"preset": "paper_light", "bg_hex": "#FBFAF7"}`）。旧键 `theme` 仍然可读，但会给出弃用警告。`audit` 因此多出三条检查：

| 类别 | 触发 | 例 |
|---|---|---|
| `style_type_scale` | 字号不在阶梯上 | `Textbox 'tb' sets 31pt, off the 'slate_dark' type scale (92, 58, 40, 28, 22, 18)` |
| `style_primitive` | 使用了风格不承载的原语 | `paper_light` 里出现 `callout` |
| `style_density` | 一页对象/卡片超过配额 | 5 个对象放进 4 个上限的主张页 |
| `card_text_bloat` | 卡片堆到 3 层文字 | `metric + label + sublabel` 的 KPI 卡 |
| `primitive_monotony` | 连续 3 页只有卡片和文字 | 三页全是 KPI 卡 |
| `no_structural_primitive` | 5 页以上没有任何图表/表格/图片 | 全卡片的文档式演示 |

卡片契约：**单行是常态，两行是 KPI，三行是例外**。只有 `label` 时按卡片阶梯的展示档（44/36/30 pt）
撑满整张卡；`metric + label` 是 KPI 形；第三层（`sublabel`）会被 `card_text_bloat` 指出，正确做法是
把那段文字移进 `note`（演讲者备注）。`style stamp` 的 blueprint 已经全部是一到两行，26 张三行 KPI 卡
已改掉。图表的数值字号由 `chart.value_label_size`（默认 26 pt）与 `chart.axis_label_size`（默认 18 pt）
控制——数值是观众来的理由，不该是 15 pt。**callout 不再接受 `badge`**：结论框上方那行永远只是
在重复体裁（范式 / 论点 / 取舍），`audit` 会报 `callout_badge`；callout 只有 `label`（主张）和
`sublabel`（支撑）。

命令行：

```bash
uv run keyflow styles                              # 列出三套风格与它们的 blueprint
uv run keyflow style show slate_dark               # 查看完整规格
uv run keyflow style stamp slate_dark three_up -o draft.json   # 生成可直接编译的场景骨架
```

`style stamp` 出的骨架自带 `"style"` 声明、合法的 geometry 和占位文案，改完文字即可 `compile`。风格文件是纯 JSON（`keyflow/styles/*.json`），可以复制一份改成自己的——加风格不需要改代码。

### 图片资产：每张图都要交代出处

图片一旦变成字节，生成图、图库图、截图、手绘就长得一模一样。`keyflow assets` 让 deck 自己交代：

```bash
keyflow assets -i deck.json                      # 列出每张图的引用与状态（tracked/missing/untracked/inline）
keyflow assets -i deck.json --add hero.png --kind generated \
  --prompt "深蓝渐变背景，无文字" --model gpt-image-1   # 复制进 assets/ 并记账
keyflow assets -i deck.json --check              # 有错误则非 0，可挂 CI
```

清单落在 `assets/manifest.json`：`sha256`、字节数、来源类别（`generated`/`stock`/`screenshot`/`user`/`diagram`）、生成图还必须记 prompt 与模型。检查项：

| 代码 | 严重度 | 含义 |
|---|---|---|
| `missing_asset` | error | 引用指向的文件不存在 |
| `asset_changed` | error | 文件与记录的 sha256 不符（图被换了没更新清单） |
| `unproven_generation` | error | 标为 generated 却没记 prompt/model |
| `untracked_asset` | warning | 文件在，但清单里没有出处 |
| `orphan_manifest_entry` | warning | 清单里有，文件没了 |
| `inline_without_provenance` | warning | data URI 内嵌图，无处可查 |
| `low_resolution` | warning | 图片像素小于放大后的显示尺寸（如 320px 的图铺到 960px 宽），会发虚 |

`keyflow verify` 会一并跑这套检查；缺图会直接报出是哪张，而不是抛异常。

分辨率按幻灯片 1920×1080 计算：`geometry.width: 0.5` 的图要占 960px 宽，文件本身不足 960px 就会被放大并判为 `low_resolution`（警告，不影响退出码）。PNG/JPEG/GIF/WebP 的尺寸从文件头读取，不引入任何图像库。

**硬规则：不要伪造替代品。** 生成不可用（无 key、模型不支持、网关报错）时，停下来告诉用户"这一页需要一张图，现在生成不了"，不要用本地绘制、色块或占位图冒充成品，也不要把这一步假装做完了。

### 调色板、卡片元素与全局导航

- **9 套 1920×1080 调色板**（通过顶层 `"palette"` 或 `--palette` 切换）：
  - `slate_dark`（默认）：深灰炭黑磨砂底 + 暖黄标题 + 深蓝卡片与虚线框
  - `midnight_indigo`：深午夜蓝纹理 + 琥珀黄标题 + 靛蓝卡片
  - `paper_light`：浅米白纸质底 + 深蓝高对比卡片（适合打印或明亮环境投影）
- **卡片可组合元素**：
  除主标签 `label` 外，卡片还支持顶部小号眉标 `badge`（标注主体——单位、年份、分层；不要放 `事实`/`THESIS` 这类认识论标记，`audit` 会报 `epistemic_badge`）、大字指标 `metric`、底部副标题 `sublabel`，以及五种语义样式 `variant`（`primary` / `accent` / `success` / `warn` / `muted`）。

### 分镜编写建议

1. **不预设视觉对象**：不要把标题、章节或逻辑节点自动转换成卡片。先确定场景要传达的关系与视觉焦点，再显式选择 `textbox`、`shape`、`chart`、`table` 或 `card`；只有卡片确实有助于表达独立信息单元时才使用。
2. **精简卡片文字**：仅当主动选择卡片时，主标题尽量控制在 1–4 个词或 12 个汉字以内，避免放置整句正文或项目符号列表。
3. **善用备注字段（`note` / `notes`）**：将背景细节、补充依据和完整论述放入对象或帧的备注中，统一沉淀到演讲者备注区。
4. **先确认叙事，再选择构图**：`outline --stage1` 只提供语义种子，不代表已完成视觉设计；由 Agent 确定对象类型、空间关系与版式后，再运行 `pace`。

---

## 工程实现思路

为了让这套视觉呈现方式稳定可靠，也便于直接交给 AI Agent 驱动，KeyFlow 在架构上做了以下取舍：

1. **声明式编译管线，不依赖 GUI 自动化**
   项目没有采用 AppleScript 或 UI 自动化去操控 Keynote 客户端，而是将整个流程实现为一个纯文本编译器：从剧本 JSON 出发，经过 `layout.py` 计算几何布局，再由 `compiler.py` 直接写出原生 `.keyx` 文档（基于 `creator-studio-doc-format`）。正常编译与校验全程无需启动 Keynote，仅在导出 PNG 预览时才调用本机 Keynote。
2. **结构设计与节奏拆帧两阶段解耦**
   无论是人工编写还是 AI 生成，同时维护最终构图与十几页中间可见状态都非常容易出错。因此 `outline` 只提取叙事种子与来源关系；Agent 完成视觉对象和构图选择后，`pace.py`（Stage 2）再依据拓扑层级、拆箱边界与密度规则确定性地拆出逐帧序列。
3. **先计算全图坐标，再按帧做可见性裁切**
   为了彻底避免翻页时已有元素的位置发生抖动，布局引擎永远只按“全部元素同时出现”的最终状态计算一次坐标与防碰撞路径；`compiler.py` 生成每一页幻灯片时，只是从这份完整几何结果中截取当前帧需要显示的元素与聚焦状态。同时，所有箭头与曲线都避开容易在转场时淡出断开的 `ConnectionLine`，统一裁剪编译为开放路径 `Shape`，使线条在 Keynote 神奇移动中也能与卡片一样稳定跟踪。
4. **用 Schema 约束边界，让 AI 专注内容与结构**
   CLI 与 `keyflow-mcp` 共用同一套校验能力。借助 [schemas/deck.schema.json](schemas/deck.schema.json) 与密度校验（`schema.py`），AI 只需负责总结观点和挑选版式；具体的坐标计算、排版层级、色板搭配与全局唯一 ID 分配全部交给确定性的代码层处理。
5. **输出可编辑的原生产物**
   自动生成很难一步到位满足所有主观审美微调。编译为原生的 `.keyx` 文件而非静态图片，意味着 KeyFlow 交付的是一份结构清晰、在 Keynote 中仍可自由拖拽、改字与追加动画的干净底稿。

---

## 协议与测试

- 项目仓库：[https://github.com/johhhhnny/keyflow](https://github.com/johhhhnny/keyflow)
- 更新日志：[CHANGELOG.md](CHANGELOG.md)
- 开源协议：[MIT License](LICENSE)
- 完整 JSON 分镜格式定义：[schemas/deck.schema.json](schemas/deck.schema.json)
- 运行自动化测试套件：
  ```bash
  uv run --extra dev pytest -v
  ```

---

## 鸣谢

本项目的视觉叙事灵感以及默认深灰磨砂风格的排版样式深受[马克的技术工作坊](https://www.youtube.com/@%E9%A9%AC%E5%85%8B%E7%9A%84%E6%8A%80%E6%9C%AF%E5%B7%A5%E4%BD%9C%E5%9D%8A) 及其教程[Keynote 動畫製作全流程，以及我對 AI 動畫的一些看法](https://www.youtube.com/watch?v=5M0bwvHcFko) 的启发，特此感谢。
