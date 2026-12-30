#!/usr/bin/env python3
"""Generate deterministic letterbox bias metrics and two WebP figures for the
labelImg AI-assisted labeling testing blind-spots post.

Run from the repository root:

    python3 tools/figures/labelimg_four_bugs.py

Output: cover.webp and letterbox-subpixel-bias.webp in
assets/img/posts/labelimg-ai-assist-four-bugs/
Needs NumPy, Matplotlib, and Pillow (drawn with Python 3.13.9,
NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0).

Geometry mirrors the public youngunghan/labelImg commits:
- Buggy (d324e41): float pad_y = (in_h - new_h) / 2.0 in inverse, int(round(pad_y)) in paste.
- Fixed (c2ecf8e): shared integer floor pad_y = float((in_h - new_h) // 2) in both directions.
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/labelimg-ai-assist-four-bugs"

BLUE = "#2a78d6"
ORANGE = "#c84b1a"
TEAL = "#1f8a70"
PURPLE = "#6f42c1"
RED = "#c92a2a"
MUTED = "#596375"
INK = "#222222"
GRID = "#e4e4e4"


def buggy_letterbox_bias(orig_w: int, orig_h: int, in_w: int = 640, in_h: int = 640) -> tuple[float, int, float, int, float, float]:
    """Return (scale, new_h, inv_pad_y, paste_top, algebraic_err, actual_bias_px)."""
    if orig_w <= 0 or orig_h <= 0 or in_w <= 0 or in_h <= 0:
        raise ValueError("dimensions must be positive")
    # end if
    scale = min(float(in_w) / float(orig_w), float(in_h) / float(orig_h))
    new_h = max(1, int(round(orig_h * scale)))
    inv_pad_y = (float(in_h) - new_h) / 2.0
    paste_top = int(round(inv_pad_y))
    # What a self-consistent unit test computes (uses inv_pad_y on BOTH sides -> always 0.0)
    y_true = 100.0
    y_alg_fwd = y_true * scale + inv_pad_y
    y_alg_inv = (y_alg_fwd - inv_pad_y) / scale
    algebraic_err = y_alg_inv - y_true
    # What actually happens when a real tensor pastes the resized image at row paste_top
    y_actual_fwd = y_true * scale + paste_top
    y_actual_inv = (y_actual_fwd - inv_pad_y) / scale
    actual_bias_px = y_actual_inv - y_true
    return scale, new_h, inv_pad_y, paste_top, algebraic_err, actual_bias_px
# end def


def fixed_letterbox_bias(orig_w: int, orig_h: int, in_w: int = 640, in_h: int = 640) -> tuple[float, int, float, int, float]:
    """Return (scale, new_h, shared_pad_y, paste_top, actual_bias_px) for c2ecf8e."""
    if orig_w <= 0 or orig_h <= 0 or in_w <= 0 or in_h <= 0:
        raise ValueError("dimensions must be positive")
    # end if
    canvas_h = int(in_h)
    scale = min(float(in_w) / float(orig_w), float(in_h) / float(orig_h))
    new_h = min(max(1, int(round(orig_h * scale))), canvas_h)
    pad_y = float((canvas_h - new_h) // 2)
    paste_top = int(pad_y)
    y_true = 100.0
    y_actual_fwd = y_true * scale + paste_top
    y_actual_inv = (y_actual_fwd - pad_y) / scale
    return scale, new_h, pad_y, paste_top, y_actual_inv - y_true
# end def


def set_style() -> None:
    plt.style.use("default")
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10.5,
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": "#98a2b3",
            "xtick.color": INK,
            "ytick.color": INK,
        }
    )
# end def


def draw_cover() -> plt.Figure:
    width, height, dpi = 1200, 630, 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)

    def pt(pixels: float) -> float:
        return pixels * 72 / dpi
    # end def

    def write(x: float, y: float, text: str, pixels: float, **kwargs) -> None:
        kwargs.setdefault("va", "center")
        fig.text(x / width, 1 - y / height, text, fontsize=pt(pixels), **kwargs)
    # end def

    # Keep ALL elements strictly inside x=[144, 1056] for 12% side-crop safety.
    # FancyBboxPatch uses pad=0.008 (9.6 px on 1200 px width), so nominal boxes
    # span x=[166, 1034] -> outer border spans ~[156, 1044].
    write(156, 92, "4 Bugs Unit Tests Missed", 44, fontweight="bold")
    write(156, 140, "AI-assisted labeling in a labelImg fork  |  youngunghan/labelImg (July 2026)", 19.5, color=MUTED)

    cards = (
        ("1", "Self-consistent math", "Round-trip tested its own formula", "+3.13 px shift at 4K", "c2ecf8e", BLUE, "#eef4fc"),
        ("2", "Single-file fixture", "Flat dir hid basename collisions", "Silent COCO overwrite", "a32acd3", PURPLE, "#f4effb"),
        ("3", "Isolated controller", "Skipped manual Delete + slider", "Qt slot ValueError crash", "a32acd3", ORANGE, "#fdf1ec"),
        ("4", "Clean-state default", "Never tested fresh or legacy pickle", "Sticky fake 'stub' boxes", "606335f · 61a9475", RED, "#fceeee"),
    )

    pad_px = 0.008 * width  # 9.6 px
    col_w = 420.0
    row_h = 122.0
    xs = (156.0 + pad_px, 156.0 + pad_px + col_w + 30.0)
    ys = (188.0 + pad_px, 188.0 + pad_px + row_h + 26.0)

    for idx, (num, blind_spot, why, failure, sha, accent, tint) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        cx = xs[col]
        cy = ys[row]
        card = FancyBboxPatch(
            (cx / width, 1 - (cy + row_h) / height), col_w / width, row_h / height,
            boxstyle="round,pad=0.008,rounding_size=0.015",
            facecolor=tint, edgecolor=accent, lw=1.6,
            transform=fig.transFigure, zorder=1,
        )
        fig.add_artist(card)
        # Number badge
        badge = FancyBboxPatch(
            ((cx + 8) / width, 1 - (cy + 42) / height), 32 / width, 32 / height,
            boxstyle="round,pad=0.002,rounding_size=0.008",
            facecolor=accent, edgecolor="none",
            transform=fig.transFigure, zorder=2,
        )
        fig.add_artist(badge)
        write(cx + 24, cy + 26, num, 18, ha="center", fontweight="bold", color="white", zorder=3)
        write(cx + 52, cy + 25, blind_spot, 18.5, fontweight="bold", color=INK, zorder=3)
        write(cx + col_w - 6, cy + 25, sha, 11.5, ha="right", color=MUTED, fontweight="bold", zorder=3)
        write(cx + 10, cy + 66, why, 14.2, color="#344054", zorder=3)
        write(cx + 10, cy + 98, f"Missed: {failure}", 15.2, fontweight="bold", color=accent, zorder=3)
    # end for

    # Footer bar strictly centered inside [156, 1044]
    write(
        600, 530,
        "Plus: CI doc-citation lint (789 groups, 06d3976)  ·  30 → 221+ tests in Phase 1–2  ·  100% deterministic repro",
        13.5, ha="center", color=TEAL, fontweight="bold",
    )
    return fig
# end def


def draw_letterbox_chart() -> plt.Figure:
    heights = list(range(986, 1001))
    buggy_shifts = [buggy_letterbox_bias(1000, h)[5] for h in heights]
    alg_errs = [buggy_letterbox_bias(1000, h)[4] for h in heights]
    fixed_shifts = [fixed_letterbox_bias(1000, h)[4] for h in heights]

    fig = plt.figure(figsize=(10.0, 5.667), dpi=120)  # exact 1200x680

    # Panel A: banker's rounding sawtooth on 1000 x h into 640 x 640
    ax1 = fig.add_axes((0.080, 0.215, 0.450, 0.625))
    colors = [BLUE if v > 0 else (ORANGE if v < 0 else "#cbd5e1") for v in buggy_shifts]
    ax1.axhline(0.0, color="#475467", lw=1.0, zorder=1)
    ax1.bar(heights, buggy_shifts, width=0.72, color=colors, edgecolor="none", zorder=3, label="d324e41 paste − inv_pad_y (blue +, orange −)")
    ax1.plot(heights, alg_errs, color="#111827", lw=1.8, ls="--", zorder=4, label="Old round-trip test (blind: 0.00 px)")
    ax1.plot(heights, fixed_shifts, color=TEAL, lw=2.2, ls="-", marker="o", ms=3.5, zorder=5, label="c2ecf8e shared floor geometry (0.00 px)")

    # Highlight two opposite-sign odd-leftover examples
    ax1.annotate(
        "h=995 (pad=1.5)\nround→2: +0.78 px",
        xy=(995, 0.78125), xytext=(986.2, 0.96),
        fontsize=7.3, color="#1d5fa7", fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": BLUE, "lw": 1.0},
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#bfdbfe", "lw": 0.9},
        zorder=6,
    )
    ax1.annotate(
        "h=992 (pad=2.5)\nround→2: −0.78 px",
        xy=(992, -0.78125), xytext=(986.2, -1.16),
        fontsize=7.3, color=ORANGE, fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 1.0},
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#fed7aa", "lw": 0.9},
        zorder=6,
    )

    ax1.set_xlim(985.2, 1000.8)
    ax1.set_ylim(-1.35, 1.32)
    ax1.set_xticks([986, 988, 990, 992, 994, 995, 996, 998, 1000])
    ax1.tick_params(axis="x", labelsize=8.0)
    ax1.set_xlabel("Input image height h (width = 1000 px → 640×640)", fontsize=9.3)
    ax1.set_ylabel("Vertical box shift (original px)", fontsize=9.5)
    ax1.set_title("A. Banker's Rounding Sign Flip (1000 × h)", fontsize=10.7, fontweight="bold", pad=10)
    ax1.grid(True, axis="y", color=GRID, lw=0.7, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.48, -0.34), ncol=1, fontsize=7.5, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    # Panel B: maximum original-pixel bias = 0.5 / scale = orig_w / 1280 for odd leftover
    ax2 = fig.add_axes((0.615, 0.215, 0.350, 0.625))
    widths = np.linspace(640, 4096, 200)
    max_bias = widths / 1280.0  # 0.5 / (640 / orig_w)
    ax2.plot(widths, max_bias, color=ORANGE, lw=2.3, label="Buggy odd-leftover |bias| = 0.5 / scale", zorder=3)
    ax2.axhline(0.0, color=TEAL, lw=2.2, label="Fixed c2ecf8e shared floor (0.00 px)", zorder=4)

    pts = (
        (1000, 1000 / 1280.0, "1000×995\n0.78 px", (760, 1.55), "left"),
        (1920, 1920 / 1280.0, "1920×1077\n1.50 px", (1520, 2.30), "center"),
        (4000, 4000 / 1280.0, "4000×3981\n3.13 px", (3050, 3.05), "center"),
    )
    for px_w, py_b, lbl, xytext, ha in pts:
        ax2.scatter([px_w], [py_b], s=44, color=ORANGE, edgecolor="white", lw=0.9, zorder=5)
        ax2.annotate(
            lbl,
            xy=(px_w, py_b), xytext=xytext,
            fontsize=7.3, color=INK, fontweight="bold", ha=ha,
            arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 1.0},
            bbox={"boxstyle": "round,pad=0.20", "facecolor": "white", "edgecolor": "#e4e7ec", "lw": 0.9},
            zorder=6,
        )
    # end for

    ax2.set_xlim(550, 4220)
    ax2.set_ylim(-0.25, 3.65)
    ax2.set_xticks([640, 1000, 1920, 3000, 4000])
    ax2.tick_params(axis="x", labelsize=8.0)
    ax2.set_xlabel("Input image width (px, 640×640 model canvas)", fontsize=9.3)
    ax2.set_ylabel("|Box shift| (original px)", fontsize=9.5)
    ax2.set_title("B. Shift Scales Linearly with Resolution", fontsize=10.7, fontweight="bold", pad=10)
    ax2.grid(True, color=GRID, lw=0.7, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.48, -0.34), ncol=1, fontsize=7.5, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    fig.suptitle(
        "Why a Self-Consistent Round-Trip Test Missed a Half-Model-Pixel Letterbox Bias (labelImg c2ecf8e)",
        fontsize=11.8, fontweight="bold", y=0.955,
    )
    return fig
# end def


def save_webp(fig: plt.Figure, name: str) -> None:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    path = OUTPUT_DIR / name
    img = Image.open(buffer).convert("RGB")
    img.save(path, format="WEBP", quality=85, method=6)
    size_kb = path.stat().st_size / 1024
    print(f"wrote {path.relative_to(ROOT)} ({img.width}x{img.height}, {size_kb:.1f} KiB)")
# end def


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    set_style()
    save_webp(draw_cover(), "cover.webp")
    save_webp(draw_letterbox_chart(), "letterbox-subpixel-bias.webp")
# end def


if __name__ == "__main__":
    main()
# end if
