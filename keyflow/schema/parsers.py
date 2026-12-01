"""Stage 1 / Stage 2 JSON parsers into typed KeyFlow dataclasses."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from keyflow.schema.models import (
    AnchorSpec,
    CanvasObjectSpec,
    ChartSeriesSpec,
    ChartSpec,
    CoverSpec,
    DeckSpec,
    EdgeSpec,
    FrameSpec,
    GridSpec,
    ImageSpec,
    ReflectionSpec,
    RegionSpec,
    SceneSpec,
    ShadowSpec,
    SpatialGeometrySpec,
    StoryClaimSpec,
    StoryModelSpec,
    StyleConfigSpec,
    TableMergeSpec,
    TableSpec,
    TextRunSpec,
    resolve_scene_layout,
)


def _parse_style_config(raw: Any) -> StyleConfigSpec | None:
    if not isinstance(raw, dict):
        return None
    return StyleConfigSpec(
        title_max_size=float(raw["title_max_size"]) if raw.get("title_max_size") is not None else None,
        subtitle_size=float(raw["subtitle_size"]) if raw.get("subtitle_size") is not None else None,
        card_corner_px=float(raw["card_corner_px"]) if raw.get("card_corner_px") is not None else None,
        arrow_width=float(raw["arrow_width"]) if raw.get("arrow_width") is not None else None,
    )




def _parse_shadow(raw: Any) -> ShadowSpec | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return ShadowSpec(enabled=raw)
    if not isinstance(raw, dict):
        return None
    return ShadowSpec(
        enabled=bool(raw.get("enabled", True)),
        radius=float(raw.get("radius", 16.0)),
        offset=float(raw.get("offset", 6.0)),
        opacity=float(raw.get("opacity", 0.35)),
        angle=float(raw.get("angle", 270.0)),
        color_hex=str(raw["color_hex"]) if raw.get("color_hex") else None,
    )


def _parse_reflection(raw: Any) -> ReflectionSpec | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return ReflectionSpec() if raw else None
    if not isinstance(raw, dict):
        return None
    return ReflectionSpec(
        opacity=float(raw.get("opacity", 0.45)),
        fade=float(raw.get("fade", 1.6)),
    )


def _style_palette(style_id: Any) -> str | None:
    """A style names its default palette; a deck naming the style inherits it."""
    if not isinstance(style_id, str) or not style_id:
        return None
    from keyflow.styles import STYLES

    spec = STYLES.get(style_id)
    return spec.palette if spec is not None else None


def _palette_preset(raw: Mapping[str, Any]) -> str | None:
    """The palette an object names: ``palette: "id"``, ``palette: {preset: ...}``, or legacy ``theme``."""
    value = raw.get("palette")
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        preset = value.get("preset")
        if isinstance(preset, str) and preset.strip():
            return preset.strip()
    theme = raw.get("theme")
    if isinstance(theme, str) and theme.strip():
        return theme.strip()
    return None


def _palette_overrides(raw: Mapping[str, Any]) -> dict[str, Any] | None:
    """Hex overrides that ride on top of the preset."""
    value = raw.get("palette")
    if not isinstance(value, dict):
        return None
    overrides = {key: item for key, item in value.items() if key != "preset"}
    return overrides or None


def parse_deck(raw: dict[str, Any]) -> DeckSpec:
    """Parse a raw JSON dictionary into typed DeckSpec dataclasses."""
    if not isinstance(raw, dict):
        raise ValueError("Deck payload must be a JSON object.")

    story_model: StoryModelSpec | None = None
    if raw.get("story_model"):
        sm_raw = raw["story_model"]
        claims = [
            StoryClaimSpec(
                id=str(cl["id"]),
                type=cl["type"],
                claim=str(cl["claim"]),
                source_quote=str(cl["source_quote"]) if cl.get("source_quote") is not None else None,
                source_id=str(cl["source_id"]) if cl.get("source_id") is not None else None,
                metric_scope=str(cl["metric_scope"]) if cl.get("metric_scope") is not None else None,
            )
            for cl in sm_raw.get("claims", [])
        ]
        story_model = StoryModelSpec(
            core_question=str(sm_raw["core_question"]) if sm_raw.get("core_question") is not None else None,
            claims=claims,
        )

    scenes: list[SceneSpec] = []
    for s_raw in raw.get("scenes", []):
        frames: list[FrameSpec] = []
        for f_raw in s_raw.get("frames") or []:
            raw_obj_states = f_raw.get("object_states") or {}
            obj_states: dict[str, dict[str, Any]] = {}
            for k, v in raw_obj_states.items():
                if not isinstance(v, dict):
                    continue
                parsed_state: dict[str, Any] = {}
                for sk, sv in v.items():
                    key = str(sk)
                    if isinstance(sv, list):
                        parsed_state[key] = [str(x) for x in sv]
                    elif isinstance(sv, str):
                        parsed_state[key] = sv
                    else:
                        parsed_state[key] = int(sv)
                obj_states[str(k)] = parsed_state
            frames.append(
                FrameSpec(
                    visible_objects=(
                        [str(x) for x in f_raw["visible_objects"]]
                        if f_raw.get("visible_objects") is not None
                        else None
                    ),
                    focus_objects=(
                        [str(x) for x in f_raw["focus_objects"]]
                        if f_raw.get("focus_objects") is not None
                        else None
                    ),
                    object_states=obj_states,
                    grouping=str(f_raw.get("grouping", "auto")),  # type: ignore[arg-type]
                    notes=str(f_raw.get("notes", "")),
                    subtitle=f_raw.get("subtitle"),
                )
            )

        grid: GridSpec | None = None
        if s_raw.get("grid"):
            g_raw = s_raw["grid"]
            grid = GridSpec(
                columns=int(g_raw.get("columns", 12)),
                rows=int(g_raw["rows"]) if g_raw.get("rows") is not None else None,
                gap=float(g_raw.get("gap", 28.0)),
            )

        regions: list[RegionSpec] = [
            RegionSpec(
                id=str(r["id"]),
                col=int(r.get("col", 1)),
                row=int(r.get("row", 1)),
                col_span=int(r.get("col_span", 12)),
                row_span=int(r.get("row_span", 1)),
                arrange=r.get("arrange", "stack"),
                gap=float(r.get("gap", 20.0)),
                padding=float(r.get("padding", 0.0)),
                title=str(r["title"]) if r.get("title") else None,
                frame=bool(r.get("frame", False)),
            )
            for r in s_raw.get("regions") or []
        ]

        objects: list[CanvasObjectSpec] = []
        for obj_raw in s_raw.get("objects") or []:
            chart_spec: ChartSpec | None = None
            if obj_raw.get("chart"):
                ch_raw = obj_raw["chart"]
                chart_spec = ChartSpec(
                    chart_type=ch_raw["chart_type"],
                    categories=[str(c) for c in ch_raw.get("categories", [])],
                    series=[
                        ChartSeriesSpec(
                            name=str(sr["name"]),
                            values=[float(v) for v in sr.get("values", [])],
                            color_hex=str(sr["color_hex"]) if sr.get("color_hex") else None,
                        )
                        for sr in ch_raw.get("series", [])
                    ],
                    title=str(ch_raw["title"]) if ch_raw.get("title") else None,
                    unit=str(ch_raw["unit"]) if ch_raw.get("unit") else None,
                    show_title=ch_raw.get("show_title"),
                    show_legend=ch_raw.get("show_legend"),
                    show_value_labels=bool(ch_raw.get("show_value_labels", True)),
                    value_label_size=float(ch_raw["value_label_size"]) if ch_raw.get("value_label_size") is not None else None,
                    axis_label_size=float(ch_raw["axis_label_size"]) if ch_raw.get("axis_label_size") is not None else None,
                    axis_min=float(ch_raw["axis_min"]) if ch_raw.get("axis_min") is not None else None,
                    axis_max=float(ch_raw["axis_max"]) if ch_raw.get("axis_max") is not None else None,
                    reveal=ch_raw.get("reveal", "whole"),
                    render_mode=ch_raw.get("render_mode", "auto"),
                    highlight_categories=[str(c) for c in ch_raw.get("highlight_categories", [])],
                    estimate_from=int(ch_raw["estimate_from"]) if ch_raw.get("estimate_from") is not None else None,
                    reference_lines=[dict(r) for r in ch_raw.get("reference_lines", []) if isinstance(r, dict)],
                )

            table_spec: TableSpec | None = None
            if obj_raw.get("table"):
                tb_raw = obj_raw["table"]
                table_spec = TableSpec(
                    headers=[str(h) for h in tb_raw.get("headers", [])],
                    rows=[[str(cell) for cell in row] for row in tb_raw.get("rows", [])],
                    title=str(tb_raw["title"]) if tb_raw.get("title") else None,
                    highlight_cols=[int(i) for i in tb_raw.get("highlight_cols", [])],
                    highlight_rows=[int(i) for i in tb_raw.get("highlight_rows", [])],
                    target_rows=[int(i) for i in tb_raw.get("target_rows", [])],
                    cell_tones=[
                        [str(t) if t is not None else None for t in row]
                        for row in tb_raw.get("cell_tones", [])
                    ],
                    merges=[
                        TableMergeSpec(
                            row=int(mg.get("row", 0)),
                            col=int(mg.get("col", 0)),
                            row_span=int(mg.get("row_span", 1)),
                            col_span=int(mg.get("col_span", 1)),
                        )
                        for mg in tb_raw.get("merges", [])
                        if isinstance(mg, dict)
                    ],
                    reveal=tb_raw.get("reveal", "whole"),
                )

            objects.append(
                CanvasObjectSpec(
                    id=str(obj_raw["id"]),
                    kind=obj_raw["kind"],
                    region=str(obj_raw["region"]) if obj_raw.get("region") else None,
                    step=int(obj_raw.get("step", 1)),
                    variant=obj_raw.get("variant", "primary"),
                    surface=obj_raw.get("surface", "filled"),
                    note=str(obj_raw.get("note", "")),
                    evidence_refs=[str(r) for r in obj_raw.get("evidence_refs", [])],
                    weight=float(obj_raw.get("weight", 1.0)),
                    label=str(obj_raw["label"]) if obj_raw.get("label") else None,
                    sublabel=str(obj_raw["sublabel"]) if obj_raw.get("sublabel") else None,
                    badge=str(obj_raw["badge"]) if obj_raw.get("badge") else None,
                    metric=str(obj_raw["metric"]) if obj_raw.get("metric") else None,
                    text=str(obj_raw["text"]) if obj_raw.get("text") else None,
                    font_size=float(obj_raw["font_size"]) if obj_raw.get("font_size") is not None else None,
                    bold=obj_raw.get("bold"),
                    italic=obj_raw.get("italic"),
                    align=obj_raw.get("align", "center"),
                    tracking=float(obj_raw["tracking"]) if obj_raw.get("tracking") is not None else None,
                    line_spacing=float(obj_raw["line_spacing"]) if obj_raw.get("line_spacing") is not None else None,
                    font_name=str(obj_raw["font_name"]) if obj_raw.get("font_name") else None,
                    fill_hex=str(obj_raw["fill_hex"]) if obj_raw.get("fill_hex") else None,
                    border_hex=str(obj_raw["border_hex"]) if obj_raw.get("border_hex") else None,
                    color_hex=str(obj_raw["color_hex"]) if obj_raw.get("color_hex") else None,
                    shape_type=obj_raw.get("shape_type", "rounded_rect"),
                    svg_path=str(obj_raw["svg_path"]) if obj_raw.get("svg_path") else None,
                    dashed=bool(obj_raw.get("dashed", False)),
                    gauge=obj_raw.get("gauge") if isinstance(obj_raw.get("gauge"), dict) else None,
                    geometry=(
                        SpatialGeometrySpec(
                            x=float(obj_raw["geometry"]["x"]),
                            y=float(obj_raw["geometry"]["y"]),
                            width=float(obj_raw["geometry"]["width"]),
                            height=float(obj_raw["geometry"]["height"]),
                            rotation=float(obj_raw["geometry"].get("rotation", 0.0)),
                        )
                        if isinstance(obj_raw.get("geometry"), dict)
                        else None
                    ),
                    shadow=_parse_shadow(obj_raw.get("shadow")),
                    reflection=_parse_reflection(obj_raw.get("reflection")),
                    runs=[
                        TextRunSpec(
                            text=str(r.get("text", "")),
                            bold=r.get("bold"),
                            italic=r.get("italic"),
                            color_hex=str(r["color_hex"]) if r.get("color_hex") else None,
                            font_size=float(r["font_size"]) if r.get("font_size") is not None else None,
                            tracking=float(r["tracking"]) if r.get("tracking") is not None else None,
                        )
                        for r in obj_raw.get("runs", [])
                        if isinstance(r, dict)
                    ],
                    image=(
                        ImageSpec(
                            src=str(obj_raw["image"]["src"]),
                            fit=obj_raw["image"].get("fit", "fill"),
                            alt=str(obj_raw["image"].get("alt", "")),
                        )
                        if isinstance(obj_raw.get("image"), dict) and obj_raw["image"].get("src")
                        else None
                    ),
                    parent=str(obj_raw["parent"]) if obj_raw.get("parent") else None,
                    z_index=int(obj_raw.get("z_index", 0)),
                    group=str(obj_raw["group"]) if obj_raw.get("group") else None,
                    anchor=(
                        AnchorSpec(
                            to=str(obj_raw["anchor"]["to"]),
                            point=str(obj_raw["anchor"].get("point", "center")),
                            offset_x=float(obj_raw["anchor"].get("offset_x", 0.0)),
                            offset_y=float(obj_raw["anchor"].get("offset_y", 0.0)),
                            width=float(obj_raw["anchor"]["width"]) if obj_raw["anchor"].get("width") is not None else None,
                            height=float(obj_raw["anchor"]["height"]) if obj_raw["anchor"].get("height") is not None else None,
                        )
                        if isinstance(obj_raw.get("anchor"), dict)
                        else None
                    ),
                    chart=chart_spec,
                    table=table_spec,
                )
            )

        connectors = [
            EdgeSpec(
                id=str(e["id"]),
                from_id=str(e["from"]),
                to_id=str(e["to"]),
                label=str(e["label"]) if e.get("label") else None,
                style=e.get("style", "solid"),
            )
            for e in s_raw.get("connectors", [])
        ]

        default_pacing = "manual" if frames else "auto"
        resolve_scene_layout(s_raw)  # rejects non-canvas scenes with a clear message
        scenes.append(
            SceneSpec(
                id=str(s_raw["id"]),
                title=str(s_raw["title"]),
                layout="canvas",
                subtitle=s_raw.get("subtitle"),
                claim=str(s_raw["claim"]) if s_raw.get("claim") is not None else None,
                visual_intent=(
                    dict(s_raw["visual_intent"])
                    if isinstance(s_raw.get("visual_intent"), dict)
                    else (str(s_raw["visual_intent"]) if s_raw.get("visual_intent") is not None else None)
                ),
                metric_scope=str(s_raw["metric_scope"]) if s_raw.get("metric_scope") is not None else None,
                evidence_refs=[str(r) for r in s_raw.get("evidence_refs", [])],
                pacing=s_raw.get("pacing", default_pacing),
                intro_note=str(s_raw.get("intro_note", "")),
                show_title=bool(s_raw.get("show_title", True)),
                palette_id=_palette_preset(s_raw),
                palette_overrides=_palette_overrides(s_raw),
                style_config=_parse_style_config(s_raw.get("style_config")),
                grid=grid,
                regions=regions,
                objects=objects,
                connectors=connectors,
                frames=frames,
            )
        )

    raw_cover = raw.get("cover")
    cover_spec: CoverSpec | None = None
    if raw_cover is True:
        cover_spec = CoverSpec(enabled=True)
    elif isinstance(raw_cover, dict):
        cover_spec = CoverSpec(
            enabled=bool(raw_cover.get("enabled", True)),
            kicker=str(raw_cover["kicker"]) if raw_cover.get("kicker") else None,
            title=str(raw_cover["title"]) if raw_cover.get("title") else None,
            subtitle=str(raw_cover["subtitle"]) if raw_cover.get("subtitle") else None,
            meta=str(raw_cover["meta"]) if raw_cover.get("meta") else None,
            align=raw_cover.get("align", "left"),
            accent_bar=bool(raw_cover.get("accent_bar", True)),
        )

    slide_size = raw.get("slide_size", {})
    return DeckSpec(
        title=str(raw.get("title", "Untitled Deck")),
        palette_id=str(_palette_preset(raw) or _style_palette(raw.get("style")) or "slate_dark"),
        style=str(raw["style"]) if raw.get("style") else None,
        palette_overrides=_palette_overrides(raw),
        slide_width=int(slide_size.get("width", 1920)),
        slide_height=int(slide_size.get("height", 1080)),
        cover=cover_spec,
        story_model=story_model,
        style_config=_parse_style_config(raw.get("style_config")),
        scenes=scenes,
    )


