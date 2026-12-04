# 最小示例

三页，用来验证安装是否成功：

| 页 | 演示什么 |
|---|---|
| 01_cover | 渐变背景 → `Slide.background`、左侧色条、两行主标题 |
| 02_chart | 带 JSON 元数据的 `<g data-pptx-replace-with="chart">` → 原生可编辑图表 |
| 03_summary | 文字卡片 + `<tspan>` 局部加粗变色 |

```bash
keyflow examples/minimal-deck
# -> examples/minimal-deck/exports/minimal-deck.keyx
```

在 Keynote 里打开即可。第 2 页的图表应当能在「图表数据」里编辑。

目录结构与 ppt-master 项目一致（`svg_output/` + `notes/`），
`notes/` 会被嵌成演讲者备注。
