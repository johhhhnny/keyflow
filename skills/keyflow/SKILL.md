---
name: keyflow
description: "Use when 将 ppt-master 的 SVG 产物转成 Keynote 原生 .keyx。"
version: 0.9.0
author: johhhhnny
license: Apache-2.0
platforms: [macos]
required_commands: [keyflow]
metadata:
  hermes:
    tags: [keynote, keyx, svg, ppt-master, slides]
    category: productivity
    related_skills: [ppt-master-local, keyx-preview]
---

# KeyFlow — SVG → 原生 `.keyx`

把 ppt-master 生成的 `svg_output/*.svg` 直转成 Keynote 原生可编辑演示文稿，
跳过 `.pptx` 中转。基于 Apple 官方 `creator-studio-doc-format` 库，
产物过 `validate_document` 校验。

## 安装（一条命令）

```bash
uv tool install --from "git+https://github.com/johhhhnny/keyflow.git" keyflow-svg
```

装完就有 `keyflow` 命令，依赖隔离在 uv 自己的环境里，不碰系统 Python。

自检（不需要 Keynote）：

```bash
git clone https://github.com/johhhhnny/keyflow.git /tmp/keyflow-check
keyflow /tmp/keyflow-check/examples/minimal-deck -o /tmp/check.keyx
# -> slides=3 objects=17 -> /tmp/check.keyx
```

## 用法

```bash
keyflow <ppt-master 项目目录>          # 自动读 svg_output/ 与 notes/
                                      # 输出 <项目>/exports/<项目名>.keyx
keyflow <svg 目录> -o out.keyx         # 也可以直接给一个目录
keyflow <单个.svg> -o page.keyx        # 或单个文件
```

常用参数：`--no-notes`（不嵌备注）、`--no-native-charts-and-tables`（图表表格回退成矢量图形）。

## 动画：--magic-move

`.keyx` 不带转场/构件动画；加 `--magic-move` 把每页按顶层分组展开成揭示帧，
用户在 Keynote 全选页面加「神奇移动」转场（勾选「使不匹配的对象渐变」）即得逐组入场。

```bash
keyflow <项目目录> --magic-move                  # auto 风格：标题/图表淡入，卡片/步骤上浮淡入
keyflow <项目目录> --magic-move --magic-move-style fade   # 全页统一淡入
```

揭示质量取决于 SVG 分组：每个叙述单元一个带描述性 id 的顶层 `<g>`
（如 `card-1`、`chart-main`、`takeaway`），标题与步骤分开；背景/页眉/页脚/装饰
用 `bg`/`header`/`footer`/`decor` 等 id 或 `data-pptx-layer` 标记，会常驻不占揭示步。
项目根有 ppt-master 的 `animations.json` 时，按其 `order`/`effect: none`/`with-previous` 编排（带 delay 的错峰逐帧揭示，delay 0 同帧）。
备注放首帧，动画帧是首帧的 depth-2 子页。页数会膨胀，定稿后再生成动画版。

产物是原生对象：文字可改、图表可在「图表数据」里编辑、表格是原生表格。
`<g data-pptx-replace-with="chart|table">` 里的 JSON 元数据会被编译成原生图表/表格。

## 验收

**只有 macOS + Keynote 能验收**。非 macOS 能正常产出 `.keyx`，但打不开。
Keynote 应用可能被改名，别按 `/Applications/Keynote.app` 找：

```bash
mdfind "kMDItemCFBundleIdentifier == 'com.apple.Keynote'"
```

打开后看导入日志，`warnings` 非零说明有对象被静默丢弃：

```bash
log show --predicate 'process == "Keynote"' --last 60s --style compact | grep "Argo import: finished"
# 目标：warnings=0, invalidValuesDropped=false
```

## 已知边界

- `.keyx` **不表达转场和动画**；动画靠 `--magic-move` 展开帧 + Keynote 手动加神奇移动。
- 文字宽度用 uharfbuzz/fontTools 量真实字宽；缺包会退回估算并在启动时告警。
- 满版背景矩形/图片会被合成进 `Slide.background`，不占内容对象、不参与转场。
- 图片按内容 sha1 存 `Data/` 一份，多页引用不重复占空间。

## 详细文档

仓库 README.md：安装、参数、项目结构、测试、远期规划。
