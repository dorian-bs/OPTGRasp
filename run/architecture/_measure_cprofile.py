"""cProfile and pyinstrument measurement + flame graph generation.

Role in runtime architecture:
    Instruments the PhysicsThread with cProfile or pyinstrument and
    generates folded-stack flame graph SVGs from cProfile output.
Key collaborators:
    - _profiler_utils.build_shared_state, wait_for_runtime
    - robot_grasp.ui.runtime.physics.PhysicsThread
Invariants and safety constraints:
    - cProfile wraps the main thread only; PhysicsThread runs in its own
      OS thread so only main-thread activity is captured.
    - Flame SVG generation is a pure function of the stats data.
"""
from __future__ import annotations

import cProfile
import os
import pstats
import time

from _profiler_utils import build_shared_state, wait_for_runtime
from robot_grasp.ui.runtime.physics import PhysicsThread


def run_cprofile(
    xml_rel: str,
    duration_s: float = 10.0,
    *,
    controller_type: str = "PID",
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
) -> cProfile.Profile:
    """Profile the physics loop using cProfile."""
    state = build_shared_state(
        xml_rel,
        controller_type=controller_type,
        speed_scale=speed_scale,
        fidelity_profile=fidelity_profile,
    )

    profiler = cProfile.Profile()
    thread = PhysicsThread(state)
    thread.daemon = True

    profiler.enable()
    thread.start()
    try:
        wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.disable()

    return profiler


def run_pyinstrument(xml_rel: str, duration_s: float = 10.0) -> str:
    """Profile using pyinstrument and return HTML output."""
    import pyinstrument

    state = build_shared_state(xml_rel)
    profiler = pyinstrument.Profiler()
    thread = PhysicsThread(state)
    thread.daemon = True

    profiler.start()
    thread.start()
    try:
        wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.stop()

    return profiler.output_html()


def build_flame_lines(stats: pstats.Stats) -> list[str]:
    """Convert cProfile stats into folded-stack lines for flame graphs."""
    lines = []
    raw = stats.stats
    for (file, line, func_name), (cc, nc, tt, ct, callers) in raw.items():
        func_label = f"{os.path.basename(file)}:{func_name}"
        if callers:
            for (cfile, cline, cfunc), caller_data in callers.items():
                caller_label = f"{os.path.basename(cfile)}:{cfunc}"
                weight = int(max(1, caller_data[2] * 1_000_000))
                lines.append(f"{caller_label};{func_label} {weight}")
        else:
            weight = int(max(1, tt * 1_000_000))
            lines.append(f"{func_label} {weight}")
    return lines


def generate_flame_svg(
    folded_lines: list[str],
    title: str = "OPT Runtime Flame Graph",
) -> str:
    """Generate an inline SVG flame graph from folded-stack lines."""
    root: dict = {"name": "all", "value": 0, "children": {}}
    for line in folded_lines:
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            continue
        stack_str, count_str = parts
        try:
            count = int(count_str)
        except ValueError:
            continue
        frames = stack_str.split(";")
        node = root
        node["value"] += count
        for frame in frames:
            if frame not in node["children"]:
                node["children"][frame] = {
                    "name": frame,
                    "value": 0,
                    "children": {},
                }
            node = node["children"][frame]
            node["value"] += count

    rects: list[dict] = []
    total = max(1, root["value"])

    def _flatten(node, depth, x_offset, total_w):
        w = (node["value"] / total) * total_w
        if w < 0.5:
            return
        rects.append(
            {
                "x": x_offset,
                "y": depth,
                "w": w,
                "name": node["name"],
                "value": node["value"],
                "pct": 100.0 * node["value"] / total,
            }
        )
        child_x = x_offset
        for child in sorted(
            node["children"].values(), key=lambda c: -c["value"]
        ):
            _flatten(child, depth + 1, child_x, total_w)
            child_x += (child["value"] / total) * total_w

    canvas_w = 1200
    _flatten(root, 0, 0, canvas_w)
    max_depth = max((r["y"] for r in rects), default=0) + 1
    row_h = 18
    canvas_h = max_depth * row_h + 80

    def _color(name: str) -> str:
        h = hash(name) & 0xFFFFFF
        return f"rgb({200 + h % 55},{80 + (h >> 8) % 80},{30 + (h >> 16) % 40})"

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" '
        f'height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}" '
        f'font-family="monospace" font-size="11">',
        f'<rect width="100%" height="100%" fill="#f8f8f8"/>',
        f'<text x="{canvas_w // 2}" y="16" text-anchor="middle" '
        f'font-size="14" font-weight="bold" fill="#333">{title}</text>',
    ]

    y_base = canvas_h - 40
    for r in rects:
        rx, ry = r["x"], y_base - (r["y"] + 1) * row_h
        rw = max(0.5, r["w"] - 0.5)
        label = r["name"]
        if len(label) * 7 > rw:
            label = label[: max(1, int(rw / 7))] + ".."
        tooltip = f'{r["name"]} ({r["pct"]:.1f}%, {r["value"] / 1e6:.3f}s)'
        svg_lines.append(
            f'<g><title>{tooltip}</title>'
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" '
            f'height="{row_h - 1}" fill="{_color(r["name"])}" rx="1"/>'
        )
        if rw > 20:
            svg_lines.append(
                f'<text x="{rx + 2:.1f}" y="{ry + 13:.1f}" '
                f'fill="#000">{label}</text>'
            )
        svg_lines.append("</g>")

    svg_lines.append("</svg>")
    return "\n".join(svg_lines)
