"""Freeform canvas scene validator (grid, regions, objects, charts, tables, connectors)."""

from __future__ import annotations

import re
from typing import Any

from keyflow.palettes import is_valid_hex_color
from keyflow.schema.references import (
    _as_float,
    _as_int,
    _check_allowed_keys,
    _check_evidence_refs,
    _check_label_density,
    _is_in,
)

# A shape may be a hairline rule/tick; 0.001 is ~1px on a 1080p canvas.
MIN_GEOMETRY_SPAN = 0.001

_SHADOW_KINDS = {"shape", "card", "callout", "textbox", "image"}


def _validate_shadow(
    obj: dict[str, Any],
    path: str,
    kind: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate the optional shadow / reflection decorations."""
    shadow = obj.get("shadow")
    if shadow is not None:
        if isinstance(shadow, dict):
            _check_allowed_keys(shadow, "shadow", f"{path}.shadow", errors)
            for key, lo, hi in (("radius", 0.0, 100.0), ("offset", 0.0, 50.0), ("opacity", 0.0, 1.0), ("angle", 0.0, 360.0)):
                if shadow.get(key) is not None:
                    val = _as_float(shadow[key])
                    if val is None or val < lo or val > hi:
                        errors.append(f"{path}.shadow.{key} must be a number in [{lo:g}, {hi:g}].")
            if shadow.get("color_hex") is not None and not is_valid_hex_color(str(shadow["color_hex"])):
                errors.append(f"{path}.shadow.color_hex: invalid hex color '{shadow['color_hex']}'.")
            if shadow.get("enabled") is not None and not isinstance(shadow["enabled"], bool):
                errors.append(f"{path}.shadow.enabled must be a boolean.")
        elif not isinstance(shadow, bool):
            errors.append(f"{path}.shadow: must be a boolean or an object.")
        if kind not in _SHADOW_KINDS:
            warnings.append(
                f"{path}.shadow: {kind} objects have no shadow in the .keyx format; the setting is ignored."
            )

    reflection = obj.get("reflection")
    if reflection is not None:
        if isinstance(reflection, dict):
            _check_allowed_keys(reflection, "reflection", f"{path}.reflection", errors)
            if reflection.get("opacity") is not None:
                val = _as_float(reflection["opacity"])
                if val is None or val < 0.0 or val > 1.0:
                    errors.append(f"{path}.reflection.opacity must be a number in [0, 1].")
            if reflection.get("fade") is not None:
                val = _as_float(reflection["fade"])
                if val is None or val < 1.0:
                    errors.append(f"{path}.reflection.fade must be a number >= 1.")
        elif not isinstance(reflection, bool):
            errors.append(f"{path}.reflection: must be a boolean or an object.")
        if kind not in _SHADOW_KINDS:
            warnings.append(
                f"{path}.reflection: {kind} objects have no reflection in the .keyx format; the setting is ignored."
            )


def _validate_table_merges(
    table: dict[str, Any],
    path: str,
    headers: list[Any],
    rows: list[Any],
    errors: list[str],
    warnings: list[str],
) -> None:
    """Validate merged cell ranges: in-bounds, non-overlapping, and actually merging."""
    merges = table.get("merges")
    if merges is None:
        return
    if not isinstance(merges, list):
        errors.append(f"{path}.merges: must be a list.")
        return
    total_rows = 1 + len(rows)
    total_cols = len(headers)
    occupied: dict[tuple[int, int], int] = {}
    for m_idx, mg in enumerate(merges):
        here = f"{path}.merges[{m_idx}]"
        if not isinstance(mg, dict):
            errors.append(f"{here}: must be an object.")
            continue
        _check_allowed_keys(mg, "table_merge", here, errors)
        row = _as_int(mg.get("row"))
        col = _as_int(mg.get("col"))
        row_span = _as_int(mg.get("row_span", 1))
        col_span = _as_int(mg.get("col_span", 1))
        if row is None or row < 0 or col is None or col < 0:
            errors.append(f"{here}: 'row' and 'col' must be non-negative integers.")
            continue
        if row_span is None or row_span < 1 or col_span is None or col_span < 1:
            errors.append(f"{here}: 'row_span' and 'col_span' must be integers >= 1.")
            continue
        if row + row_span > total_rows or col + col_span > total_cols:
            errors.append(
                f"{here}: range exceeds the table ({total_rows} rows incl. header, {total_cols} columns)."
            )
            continue
        if row_span == 1 and col_span == 1:
            warnings.append(f"{here}: a 1x1 merge does nothing; drop it or widen the span.")
        for rr in range(row, row + row_span):
            for cc in range(col, col + col_span):
                if (rr, cc) in occupied:
                    errors.append(
                        f"{here}: cell (row {rr}, col {cc}) already merged by merges[{occupied[(rr, cc)]}]."
                    )
                    break
                occupied[(rr, cc)] = m_idx
            else:
                continue
            break


_TRACKING_RANGE = (-20.0, 40.0)
_LINE_SPACING_RANGE = (0.7, 3.0)


def _validate_typography(obj: dict[str, Any], where: str, errors: list[str]) -> None:
    """Tracking, leading and per-object font family: cheap to check, very visible when wrong."""
    tracking = obj.get("tracking")
    if tracking is not None:
        val = _as_float(tracking)
        if val is None or not (_TRACKING_RANGE[0] <= val <= _TRACKING_RANGE[1]):
            errors.append(f"{where}.tracking: must be a number in [{_TRACKING_RANGE[0]:g}, {_TRACKING_RANGE[1]:g}].")
    spacing = obj.get("line_spacing")
    if spacing is not None:
        val = _as_float(spacing)
        if val is None or not (_LINE_SPACING_RANGE[0] <= val <= _LINE_SPACING_RANGE[1]):
            errors.append(
                f"{where}.line_spacing: must be a number in [{_LINE_SPACING_RANGE[0]:g}, {_LINE_SPACING_RANGE[1]:g}]."
            )
    if obj.get("italic") is not None and not isinstance(obj["italic"], bool):
        errors.append(f"{where}.italic: must be a boolean.")
    font_name = obj.get("font_name")
    if font_name is not None and (not isinstance(font_name, str) or not font_name.strip()):
        errors.append(f"{where}.font_name: must be a non-empty string.")


def _validate_text_runs(runs: Any, path: str, errors: list[str]) -> None:
    """Validate an inline rich-text run list (styled spans inside one textbox)."""
    if not isinstance(runs, list) or not runs:
        errors.append(f"{path}.runs: must be a non-empty list.")
        return
    for r_idx, run in enumerate(runs):
        here = f"{path}.runs[{r_idx}]"
        if not isinstance(run, dict):
            errors.append(f"{here}: must be an object.")
            continue
        _check_allowed_keys(run, "text_run", here, errors)
        text = run.get("text")
        if not isinstance(text, str):
            errors.append(f"{here}: missing 'text'.")
        if run.get("bold") is not None and not isinstance(run["bold"], bool):
            errors.append(f"{here}.bold must be a boolean.")
        if run.get("color_hex") is not None and not is_valid_hex_color(str(run["color_hex"])):
            errors.append(f"{here}.color_hex: invalid hex color '{run['color_hex']}'.")
        if run.get("font_size") is not None:
            size = _as_float(run["font_size"])
            if size is None or size < 10 or size > 140:
                errors.append(f"{here}.font_size must be a number in [10, 140].")


_IMAGE_SUFFIXES = re.compile(r"\.(png|jpe?g|webp|gif)$", re.IGNORECASE)


def _validate_canvas_scene(
    s: dict[str, Any],
    *,
    prefix: str,
    claim_ids: set[str],
    errors: list[str],
    warnings: list[str],
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    """Validate grid, regions, freeform .keyx objects, and cross-object connectors."""
    grid_cols = 12
    grid_rows: int | None = None
    if s.get("grid") is not None:
        g = s["grid"]
        if not isinstance(g, dict):
            errors.append(f"{prefix}.grid must be an object.")
        else:
            _check_allowed_keys(g, "grid", f"{prefix}.grid", errors)
            cols_val = _as_int(g.get("columns", 12))
            if cols_val is None or cols_val < 1 or cols_val > 24:
                errors.append(f"{prefix}.grid.columns must be an integer in [1, 24].")
            else:
                grid_cols = cols_val
            if g.get("rows") is not None:
                rows_val = _as_int(g["rows"])
                if rows_val is None or rows_val < 1 or rows_val > 12:
                    errors.append(f"{prefix}.grid.rows must be an integer in [1, 12].")
                else:
                    grid_rows = rows_val
            if "gap" in g:
                gap_val = _as_float(g["gap"])
                if gap_val is None or gap_val < 0:
                    errors.append(f"{prefix}.grid.gap must be non-negative.")

    region_ids: set[str] = set()
    occupied_cells: dict[tuple[int, int], str] = {}
    valid_arranges = {"stack", "row", "grid"}
    if s.get("regions") is not None:
        regs = s["regions"]
        if not isinstance(regs, list):
            errors.append(f"{prefix}.regions must be a list.")
        else:
            for r_idx, reg in enumerate(regs):
                if not isinstance(reg, dict):
                    errors.append(f"{prefix}.regions[{r_idx}]: must be an object.")
                    continue
                _check_allowed_keys(reg, "region", f"{prefix}.regions[{r_idx}]", errors)
                rid = reg.get("id")
                if not isinstance(rid, str) or not rid:
                    errors.append(f"{prefix}.regions[{r_idx}]: missing 'id'.")
                    continue
                if rid in region_ids:
                    errors.append(f"{prefix}: duplicate region id '{rid}'.")
                else:
                    region_ids.add(rid)
                arrange = reg.get("arrange", "stack")
                if not _is_in(arrange, valid_arranges):
                    errors.append(f"{prefix}.regions['{rid}']: invalid arrange '{arrange}'.")
                if reg.get("gap") is not None:
                    rgap = _as_float(reg["gap"])
                    if rgap is None or rgap < 0:
                        errors.append(f"{prefix}.regions['{rid}'].gap: must be a non-negative number.")
                if reg.get("padding") is not None:
                    rpad = _as_float(reg["padding"])
                    if rpad is None or rpad < 0:
                        errors.append(f"{prefix}.regions['{rid}'].padding: must be a non-negative number.")
                if reg.get("frame") is not None and not isinstance(reg["frame"], bool):
                    errors.append(f"{prefix}.regions['{rid}'].frame: must be a boolean.")
                if reg.get("title") is not None and not isinstance(reg["title"], str):
                    errors.append(f"{prefix}.regions['{rid}'].title: must be a string.")
                col = _as_int(reg.get("col", 1))
                row = _as_int(reg.get("row", 1))
                cspan = _as_int(reg.get("col_span", 12))
                rspan = _as_int(reg.get("row_span", 1))
                if col is None or row is None or cspan is None or rspan is None:
                    errors.append(
                        f"{prefix}.regions['{rid}']: col, row, col_span, and row_span must be integers."
                    )
                    continue
                if col < 1 or cspan < 1 or col + cspan - 1 > grid_cols:
                    errors.append(
                        f"{prefix}.regions['{rid}']: col={col}, col_span={cspan} exceeds grid columns={grid_cols}."
                    )
                if row < 1 or rspan < 1 or (grid_rows is not None and row + rspan - 1 > grid_rows):
                    errors.append(
                        f"{prefix}.regions['{rid}']: row={row}, row_span={rspan} out of grid row bounds."
                    )
                for rr in range(max(1, row), max(1, row) + max(0, rspan)):
                    for cc in range(max(1, col), max(1, col) + max(0, cspan)):
                        prev = occupied_cells.get((rr, cc))
                        if prev and prev != rid:
                            errors.append(
                                f"{prefix}.regions['{rid}']: overlaps grid cell ({rr}, {cc}) with region '{prev}'."
                            )
                        else:
                            occupied_cells[(rr, cc)] = rid

    valid_kinds = {"chart", "table", "card", "textbox", "shape", "callout", "image"}
    valid_image_fits = {"fill", "fit", "stretch"}
    valid_variants = {"primary", "accent", "muted", "success", "warn"}
    valid_surfaces = {"filled", "ghost", "borderless", "accent_bar"}
    valid_chart_types = {"column", "bar", "pie", "donut", "line", "area", "stacked_column", "stacked_bar", "scatter", "waterfall", "football_field", "radar", "progress_bars"}
    valid_chart_reveals = {"whole", "by_series", "by_category"}
    valid_chart_render_modes = {"auto", "vector", "native"}
    valid_table_reveals = {"whole", "by_row", "by_column"}
    valid_shape_types = {"rounded_rect", "rect", "ellipse", "pill", "custom"}

    object_map: dict[str, dict[str, Any]] = {}
    raw_objects = s.get("objects")
    if raw_objects is None:
        errors.append(f"{prefix}: layout='canvas' requires an 'objects' list.")
        return set(), object_map
    if not isinstance(raw_objects, list):
        errors.append(f"{prefix}.objects must be a list.")
        return set(), object_map

    for o_idx, obj in enumerate(raw_objects):
        if not isinstance(obj, dict):
            errors.append(f"{prefix}.objects[{o_idx}]: must be an object.")
            continue
        oid = obj.get("id")
        where = f"{prefix}.objects['{oid}']" if isinstance(oid, str) and oid else f"{prefix}.objects[{o_idx}]"
        _check_allowed_keys(obj, "canvas_object", where, errors)
        if not isinstance(oid, str) or not oid:
            errors.append(f"{prefix}.objects[{o_idx}]: missing 'id'.")
            continue
        if oid in object_map:
            errors.append(f"{prefix}: duplicate object id '{oid}'.")
            continue
        if oid == "title" or (oid.startswith("reg_") and oid.endswith("_title")):
            errors.append(
                f"{prefix}.objects['{oid}']: id is reserved for the compiler's generated "
                "scene/region title textbox; rename the object."
            )
            continue
        object_map[oid] = obj
        _check_evidence_refs(obj, claim_ids, f"{prefix}.objects['{oid}']", errors)

        kind = obj.get("kind")
        if not isinstance(kind, str) or kind not in valid_kinds:
            errors.append(f"{prefix}.objects['{oid}']: invalid kind '{kind}'.")
            continue

        reg_ref = obj.get("region")
        if reg_ref is not None and (not isinstance(reg_ref, str) or (region_ids and reg_ref not in region_ids)):
            errors.append(f"{prefix}.objects['{oid}']: unknown region '{reg_ref}'.")

        variant = obj.get("variant", "primary")
        if not _is_in(variant, valid_variants):
            errors.append(f"{prefix}.objects['{oid}']: invalid variant '{variant}'.")
        surface = obj.get("surface", "filled")
        if not _is_in(surface, valid_surfaces):
            errors.append(f"{prefix}.objects['{oid}']: invalid surface '{surface}'.")

        step_val = _as_int(obj.get("step", 1))
        if step_val is None or step_val < 0:
            errors.append(f"{prefix}.objects['{oid}']: 'step' must be a non-negative integer.")

        if "weight" in obj:
            w_val = _as_float(obj["weight"])
            if w_val is None or w_val < 0.1:
                errors.append(f"{prefix}.objects['{oid}'].weight: must be a finite number >= 0.1.")

        if obj.get("font_size") is not None:
            fs_val = _as_float(obj["font_size"])
            if fs_val is None or fs_val < 10.0 or fs_val > 140.0:
                errors.append(f"{prefix}.objects['{oid}'].font_size: must be a finite number in [10, 140].")

        if obj.get("bold") is not None and not isinstance(obj["bold"], bool):
            errors.append(f"{prefix}.objects['{oid}'].bold: must be a boolean.")
        if obj.get("dashed") is not None and not isinstance(obj["dashed"], bool):
            errors.append(f"{prefix}.objects['{oid}'].dashed: must be a boolean.")
        if obj.get("align") is not None and not _is_in(obj["align"], {"left", "center", "right"}):
            errors.append(f"{prefix}.objects['{oid}'].align: invalid align '{obj['align']}'.")
        if obj.get("z_index") is not None and _as_int(obj["z_index"]) is None:
            errors.append(f"{prefix}.objects['{oid}'].z_index: must be an integer.")
        if obj.get("group") is not None and (not isinstance(obj["group"], str) or not obj["group"]):
            errors.append(f"{prefix}.objects['{oid}'].group: must be a non-empty string.")
        # An object without geometry is placed by its region slot, anchors, or the
        # fallback stack, so an absent geometry is not an error on its own.
        if obj.get("geometry") is not None:
            geo = obj["geometry"]
            if not isinstance(geo, dict):
                errors.append(f"{prefix}.objects['{oid}'].geometry: must be an object.")
            else:
                for gk in ("x", "y", "width", "height"):
                    gv = _as_float(geo.get(gk))
                    lo = MIN_GEOMETRY_SPAN if gk in ("width", "height") else 0.0
                    if gv is None or gv < lo or gv > 1.0:
                        errors.append(f"{prefix}.objects['{oid}'].geometry.{gk}: must be in [{lo}, 1.0].")
                if geo.get("rotation") is not None:
                    rot = _as_float(geo["rotation"])
                    if rot is None or rot < -360.0 or rot > 360.0:
                        errors.append(f"{prefix}.objects['{oid}'].geometry.rotation: must be in [-360, 360].")
        if obj.get("anchor") is not None:
            anc = obj["anchor"]
            if not isinstance(anc, dict):
                errors.append(f"{prefix}.objects['{oid}'].anchor: must be an object.")
            else:
                if not isinstance(anc.get("to"), str) or not anc.get("to"):
                    errors.append(f"{prefix}.objects['{oid}'].anchor: missing 'to' object id.")
                pts = {"center", "top", "bottom", "left", "right", "top_left", "top_right", "bottom_left", "bottom_right"}
                if anc.get("point") is not None and not _is_in(anc["point"], pts):
                    errors.append(f"{prefix}.objects['{oid}'].anchor.point: invalid point '{anc['point']}'.")
                for ak in ("offset_x", "offset_y"):
                    if anc.get(ak) is not None:
                        av = _as_float(anc[ak])
                        if av is None or av < -1.0 or av > 1.0:
                            errors.append(f"{prefix}.objects['{oid}'].anchor.{ak}: must be in [-1.0, 1.0].")
                for ak in ("width", "height"):
                    if anc.get(ak) is not None:
                        av = _as_float(anc[ak])
                        if av is None or av < 0.01 or av > 1.0:
                            errors.append(f"{prefix}.objects['{oid}'].anchor.{ak}: must be in [0.01, 1.0].")

        for hex_field in ("fill_hex", "border_hex", "color_hex"):
            if obj.get(hex_field) is not None and not is_valid_hex_color(str(obj[hex_field])):
                errors.append(f"{prefix}.objects['{oid}'].{hex_field}: invalid hex color '{obj[hex_field]}'.")

        _validate_shadow(obj, f"{prefix}.objects['{oid}']", kind, errors, warnings)

        if kind == "image":
            img = obj.get("image")
            if not isinstance(img, dict):
                errors.append(f"{prefix}.objects['{oid}']: kind='image' requires an 'image' object.")
            else:
                _check_allowed_keys(img, "image", f"{prefix}.objects['{oid}'].image", errors)
                src = img.get("src")
                if not isinstance(src, str) or not src.strip():
                    errors.append(f"{prefix}.objects['{oid}'].image: missing 'src'.")
                elif not src.startswith("data:") and not _IMAGE_SUFFIXES.search(src):
                    warnings.append(
                        f"{prefix}.objects['{oid}'].image.src: '{src}' is not a PNG/JPEG/WebP/GIF file; "
                        "Keynote may not render it."
                    )
                fit = img.get("fit", "fill")
                if not _is_in(fit, valid_image_fits):
                    errors.append(
                        f"{prefix}.objects['{oid}'].image.fit: invalid fit '{fit}' "
                        f"(expected one of {sorted(valid_image_fits)})."
                    )
                if img.get("alt") is not None and not isinstance(img["alt"], str):
                    errors.append(f"{prefix}.objects['{oid}'].image.alt must be a string.")

        elif kind in ("card", "callout"):
            lbl = obj.get("label")
            if not isinstance(lbl, str) or not lbl:
                errors.append(f"{prefix}.objects['{oid}']: kind='{kind}' requires 'label'.")
            else:
                _check_label_density(
                    f"{prefix}.objects['{oid}']",
                    lbl,
                    obj.get("sublabel") if isinstance(obj.get("sublabel"), str) else None,
                    obj.get("badge") if isinstance(obj.get("badge"), str) else None,
                    obj.get("metric") if isinstance(obj.get("metric"), str) else None,
                    warnings,
                )
        elif kind == "textbox":
            _validate_typography(obj, f"{prefix}.objects['{oid}']", errors)
            runs = obj.get("runs")
            if runs is not None:
                _validate_text_runs(runs, f"{prefix}.objects['{oid}']", errors)
                has_runs = isinstance(runs, list) and any(
                    isinstance(r, dict) and isinstance(r.get("text"), str) and r["text"] for r in runs
                )
            else:
                has_runs = False
            if not has_runs and (not isinstance(obj.get("text"), str) or not obj.get("text")):
                errors.append(
                    f"{prefix}.objects['{oid}']: kind='textbox' requires non-empty 'text' or 'runs'."
                )
        elif kind == "shape":
            st = obj.get("shape_type", "rounded_rect")
            if not _is_in(st, valid_shape_types):
                errors.append(f"{prefix}.objects['{oid}']: invalid shape_type '{st}'.")
            if st == "custom" and (not isinstance(obj.get("svg_path"), str) or not obj.get("svg_path")):
                errors.append(f"{prefix}.objects['{oid}']: shape_type='custom' requires 'svg_path'.")
        elif kind == "chart":
            ch = obj.get("chart")
            if not isinstance(ch, dict):
                errors.append(f"{prefix}.objects['{oid}']: kind='chart' requires 'chart' object.")
            else:
                _check_allowed_keys(ch, "chart", f"{prefix}.objects['{oid}'].chart", errors)
                ctype = ch.get("chart_type")
                if not _is_in(ctype, valid_chart_types):
                    errors.append(f"{prefix}.objects['{oid}'].chart: invalid chart_type '{ctype}'.")
                crev = ch.get("reveal", "whole")
                if not _is_in(crev, valid_chart_reveals):
                    errors.append(f"{prefix}.objects['{oid}'].chart: invalid reveal '{crev}'.")
                crm = ch.get("render_mode", "auto")
                if not _is_in(crm, valid_chart_render_modes):
                    errors.append(f"{prefix}.objects['{oid}'].chart: invalid render_mode '{crm}'.")
                cats = ch.get("categories")
                series = ch.get("series")
                if not isinstance(cats, list) or not cats or not all(isinstance(c, str) and c for c in cats):
                    errors.append(f"{prefix}.objects['{oid}'].chart: 'categories' must be a non-empty list of strings.")
                    cats = []
                ax_min_val: float | None = None
                ax_max_val: float | None = None
                if ch.get("axis_min") is not None:
                    ax_min_val = _as_float(ch["axis_min"])
                    if ax_min_val is None:
                        errors.append(f"{prefix}.objects['{oid}'].chart.axis_min: must be a finite number.")
                if ch.get("axis_max") is not None:
                    ax_max_val = _as_float(ch["axis_max"])
                    if ax_max_val is None:
                        errors.append(f"{prefix}.objects['{oid}'].chart.axis_max: must be a finite number.")
                if ax_min_val is not None and ax_max_val is not None and ax_min_val >= ax_max_val:
                    errors.append(
                        f"{prefix}.objects['{oid}'].chart: axis_min ({ax_min_val}) must be < axis_max ({ax_max_val})."
                    )
                if ch.get("show_title") is not None and not isinstance(ch["show_title"], bool):
                    errors.append(f"{prefix}.objects['{oid}'].chart.show_title: must be a boolean.")
                if ch.get("show_legend") is not None and not isinstance(ch["show_legend"], bool):
                    errors.append(f"{prefix}.objects['{oid}'].chart.show_legend: must be a boolean.")
                if "show_value_labels" in ch and not isinstance(ch["show_value_labels"], bool):
                    errors.append(f"{prefix}.objects['{oid}'].chart.show_value_labels: must be a boolean.")
                if not isinstance(series, list) or not series:
                    errors.append(f"{prefix}.objects['{oid}'].chart: 'series' must be a non-empty list.")
                else:
                    for sr_idx, sr in enumerate(series):
                        if not isinstance(sr, dict):
                            errors.append(f"{prefix}.objects['{oid}'].chart.series[{sr_idx}]: must be an object.")
                            continue
                        _check_allowed_keys(sr, "chart_series", f"{prefix}.objects['{oid}'].chart.series[{sr_idx}]", errors)
                        if not isinstance(sr.get("name"), str) or not sr.get("name"):
                            errors.append(f"{prefix}.objects['{oid}'].chart.series[{sr_idx}]: missing 'name'.")
                        vals = sr.get("values")
                        if not isinstance(vals, list) or (cats and len(vals) != len(cats)):
                            errors.append(
                                f"{prefix}.objects['{oid}'].chart.series[{sr_idx}]: 'values' length must match 'categories' ({len(cats)})."
                            )
                        elif any(_as_float(v) is None for v in vals):
                            errors.append(f"{prefix}.objects['{oid}'].chart.series[{sr_idx}]: all values must be numeric.")
                        if sr.get("color_hex") is not None and not is_valid_hex_color(str(sr["color_hex"])):
                            errors.append(
                                f"{prefix}.objects['{oid}'].chart.series[{sr_idx}].color_hex: invalid hex '{sr['color_hex']}'."
                            )
        elif kind == "table":
            tb = obj.get("table")
            if not isinstance(tb, dict):
                errors.append(f"{prefix}.objects['{oid}']: kind='table' requires 'table' object.")
            else:
                _check_allowed_keys(tb, "table", f"{prefix}.objects['{oid}'].table", errors)
                trev = tb.get("reveal", "whole")
                if not _is_in(trev, valid_table_reveals):
                    errors.append(f"{prefix}.objects['{oid}'].table: invalid reveal '{trev}'.")
                hdrs = tb.get("headers")
                trows = tb.get("rows")
                if not isinstance(hdrs, list) or not hdrs or not all(isinstance(h, str) for h in hdrs):
                    errors.append(f"{prefix}.objects['{oid}'].table: 'headers' must be a non-empty list of strings.")
                    hdrs = []
                if not isinstance(trows, list) or not trows:
                    errors.append(f"{prefix}.objects['{oid}'].table: 'rows' must be a non-empty list.")
                    trows = []
                else:
                    for r_idx, row in enumerate(trows):
                        if not isinstance(row, list) or (hdrs and len(row) != len(hdrs)) or not all(isinstance(cell, str) for cell in row):
                            errors.append(
                                f"{prefix}.objects['{oid}'].table.rows[{r_idx}]: must be a list of {len(hdrs)} strings matching headers."
                            )
                _validate_table_merges(tb, f"{prefix}.objects['{oid}'].table", hdrs, trows, errors, warnings)
                for hl_key, limit in (("highlight_cols", len(hdrs)), ("highlight_rows", len(trows))):
                    if hl_key in tb and tb[hl_key] is not None:
                        hl_vals = tb[hl_key]
                        if not isinstance(hl_vals, list):
                            errors.append(f"{prefix}.objects['{oid}'].table.{hl_key}: must be a list of integers.")
                        else:
                            for idx_val in hl_vals:
                                iv = _as_int(idx_val)
                                if iv is None or iv < 0 or (limit > 0 and iv >= limit):
                                    errors.append(
                                        f"{prefix}.objects['{oid}'].table.{hl_key}: index {idx_val!r} out of range [0, {max(0, limit - 1)}]."
                                    )
    # Fields that only one object kind honours; flag the rest instead of dropping them.
    for oid, obj in object_map.items():
        k = obj.get("kind")
        if obj.get("runs") is not None and k != "textbox":
            warnings.append(
                f"{prefix}.objects['{oid}'].runs: rich-text runs only apply to kind='textbox'; "
                f"they are ignored on '{k}'."
            )

    # Validate parent containers (a drawable object that visually owns child objects)
    for oid, obj in object_map.items():
        parent = obj.get("parent")
        if parent is None:
            continue
        if parent == oid:
            errors.append(f"{prefix}.objects['{oid}'].parent: an object cannot be its own parent.")
            continue
        if parent not in object_map:
            errors.append(f"{prefix}.objects['{oid}'].parent: unknown parent object '{parent}'.")
            continue
        chain: list[str] = []
        cur: str | None = parent
        while cur is not None:
            if cur == oid or cur in chain:
                errors.append(
                    f"{prefix}.objects['{oid}'].parent: parent chain cycles through "
                    f"{' -> '.join([oid, *chain, cur])}."
                )
                break
            chain.append(cur)
            cur = object_map.get(cur, {}).get("parent")

    # A group appears and moves as one object, so its members must share a step
    group_steps: dict[str, set[int]] = {}
    for _oid, obj in object_map.items():
        pid = obj.get("parent")
        if isinstance(pid, str) and pid in object_map:
            steps = group_steps.setdefault(pid, {int(object_map[pid].get("step", 1))})
            steps.add(int(obj.get("step", 1)))
    for pid, steps in sorted(group_steps.items()):
        if len(steps) > 1:
            warnings.append(
                f"{prefix}.objects['{pid}']: group members declare different 'step' values {sorted(steps)}; "
                "the cluster stays ungrouped until every member is visible. Give them one step to keep it atomic."
            )

    # Validate anchor targets & detect anchor cycles
    for oid, obj in object_map.items():
        anc = obj.get("anchor")
        if not isinstance(anc, dict):
            continue
        target_id = anc.get("to")
        if isinstance(target_id, str) and target_id not in object_map:
            errors.append(f"{prefix}.objects['{oid}'].anchor: unknown target '{target_id}'.")
            continue
        seen_chain = {oid}
        cur = target_id
        while isinstance(cur, str) and cur in object_map:
            if cur in seen_chain:
                errors.append(f"{prefix}.objects['{oid}'].anchor: cyclic anchor dependency involving '{cur}'.")
                break
            seen_chain.add(cur)
            next_anc = object_map[cur].get("anchor")
            cur = next_anc.get("to") if isinstance(next_anc, dict) else None

    connectors = s.get("connectors", [])
    if not isinstance(connectors, list):
        errors.append(f"{prefix}.connectors must be a list.")
    else:
        conn_ids: set[str] = set()
        for e_idx, e in enumerate(connectors):
            if not isinstance(e, dict):
                errors.append(f"{prefix}.connectors[{e_idx}]: must be an object.")
                continue
            _check_allowed_keys(e, "edge", f"{prefix}.connectors[{e_idx}]", errors)
            eid = e.get("id")
            if not isinstance(eid, str) or not eid:
                errors.append(f"{prefix}.connectors[{e_idx}]: missing 'id'.")
            elif eid in conn_ids:
                errors.append(f"{prefix}: duplicate connector id '{eid}'.")
            else:
                conn_ids.add(eid)
            if not _is_in(e.get("from"), object_map):
                errors.append(f"{prefix}.connectors['{eid}']: unknown 'from' object '{e.get('from')}'.")
            if not _is_in(e.get("to"), object_map):
                errors.append(f"{prefix}.connectors['{eid}']: unknown 'to' object '{e.get('to')}'.")

    return set(object_map), object_map


