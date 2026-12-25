# 更新日志 / Changelog

## v0.9.0 — 2026-12-25

这一版给 Keynote 加上了动画：.keyx 1.0 本身不支持转场与构件动画，`--magic-move` 把时序展开成多帧页，在 Keynote 里全选页面加「神奇移动」即可得到补间动画，大体复现 ppt-master 在 PPTX 上实现的动画效果。

### 新增

- **`--magic-move` 神奇移动动画**：按语义分组逐帧揭示（fade / rise，效果按组 id 语义分档）；背景、页眉、装饰等常驻元素不占揭示步；读 ppt-master 的 `animations.json` sidecar 编排（顺序、`effect: none` 常驻、with-previous 错峰拆帧）；动画帧是内容页的 depth 子页，演讲者备注放在每页首帧。用法：`keyflow convert <project> --magic-move`，Keynote 打开后全选页面 → 神奇移动 → 勾选「使不匹配的对象渐变」。
- **旋转走原生 angle**：SVG rotate 输出为 .keyx 的 `Geometry.angle` 而非烘焙坐标，神奇移动时边移边转，平时也可按角度编辑；帧间共用路径定义 + space 等比拉伸，圆角缩放不再跳变。

### 升级

```bash
uv tool upgrade keyflow-svg
# 或重装
uv tool install --force --from "git+https://github.com/johhhhnny/keyflow.git@v0.9.0" keyflow-svg
keyflow --version    # keyflow 0.9.0
```

---

### English summary

v0.9.0 adds animation to Keynote: since .keyx 1.0 has no transitions or builds, `--magic-move` expands timing into frame slides — select all slides in Keynote, add Magic Move, and tick "Fade unmatched objects" to get tweened animation close to ppt-master's PPTX output. It reveals semantic groups frame by frame (fade/rise by group-id semantics), keeps chrome (background/header/decor) resident, reads ppt-master's `animations.json` sidecar (order, `effect: none`, with-previous stagger split into frames), nests frames as depth child slides with notes on each first frame, and emits rotation as native `Geometry.angle` so objects rotate while moving.

## v0.8.0 — 2026-12-25

这一版把「转换是否可信」和「ppt-master 产物保真度」两件事一起做扎实了：丢弃不再静默，文字样式不再丢失。

### 修复

- **文字样式不再丢失**：ppt-master 把真实样式写在内层 `<tspan>` 上，旧版只读外层 `<text>` 的默认值，导致标题缩成正文、深色页黑字压深蓝底。现在按 run 逐段继承 fill / 字号 / 字重 / 字体 / 字距，内层优先。
- **文本框不再挤压换行**：字宽估算改按字符类别（大写、W/M、中文、数字分别计算），加粗全大写标题不会再断行。
- **箭头回来了**：SVG marker 转成 .keyx 原生线端装饰——带箭头的直线就是一条带箭头样式的原生线，在 Keynote 里可直接改箭头样式。
- **图表定轴不再崩溃**：ppt-master 图表元数据的 `axes.value.minimum/maximum` 浮点数正确包装保留；原生图表/表格转换失败时回退矢量并记入报告，不再整份崩溃。

### 新增

- **转换报告**：不支持元素、CSS 类、斜体/下划线、图片缺失/外链、图表表格回退等不再静默丢弃，逐项报告页码与原因；`--strict` 有警告即失败，`--report PATH` 输出 JSON。
- **图片安全边界**：图片默认只嵌项目目录内的，`../` 越界、绝对路径、符号链接逃逸、`file://` 均拒绝并报告；`--allow-external-images` 可显式放行。含 `<!ENTITY` 声明的 SVG 直接拒绝。
- **CLI 人话报错**：输入不存在、无 SVG、XML 解析失败等问题给出 `error:` + `hint:` 两行说明；`--verbose` 看完整 traceback；退出码 0 成功 / 1 strict 警告或内部错误 / 2 输入错误。

### 升级

```bash
uv tool upgrade keyflow-svg
# 或重装
uv tool install --force --from "git+https://github.com/johhhhnny/keyflow.git@v0.8.0" keyflow-svg
keyflow --version    # keyflow 0.8.0
```

---

### English summary

v0.8.0 makes conversion trustworthy and faithful: per-run `tspan` style inheritance (ppt-master text styles no longer lost), character-class text-width estimation (no more squeezed line wraps), SVG markers mapped to native Keynote line-end arrows, chart axis min/max fixed with vector fallback reporting, a conversion report (`--strict`, `--report`) so nothing is silently dropped, image path safety boundaries (`--allow-external-images` to opt out), and human-readable CLI errors with `error:`/`hint:` lines. Upgrade with `uv tool upgrade keyflow-svg`.
