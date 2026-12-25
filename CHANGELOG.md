# 更新日志 / Changelog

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
