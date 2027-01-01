#!/usr/bin/env python3
"""Draw the two figures for the RTSP reconnect GOP clock drift post.

Run from the repository root:

    python3 tools/figures/rtsp_gop_clock.py

Output: cover.webp and gop-clock-drift.webp in
assets/img/posts/rtsp-reconnect-gop-clock-drift/
Needs NumPy, Matplotlib and Pillow (drawn with Python 3.13.9,
NumPy 2.3.5, Matplotlib 3.10.6 and Pillow 12.0.0).

All timings and sessions are synthetic: a 30 fps stream with a uniform
250-frame GOP (8.333 s), comparing naive t=0 reset, open-latency rounding,
and CAP_PROP_PTS grid snapping.
"""

import io
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/rtsp-reconnect-gop-clock-drift"

FPS = 30.0
GOP_FRAMES = 250
GOP_S = GOP_FRAMES / FPS
GRID_TOL_S = 0.4
MAX_PLAUSIBLE_N = 60

BLUE = "#2a78d6"
ORANGE = "#eb6834"
TEAL = "#1f8a70"
MUTED = "#667085"
INK = "#222222"
GRID = "#e4e4e4"
BAND = "#ececec"


def pts_to_seconds(pts_raw, fps):
    """Convert OpenCV CAP_PROP_PTS (FPS-based time base) to seconds."""
    if not math.isfinite(fps) or fps <= 0.0:
        raise ValueError(f"fps must be finite and positive, got {fps!r}")
    # end if
    if pts_raw is None or not math.isfinite(pts_raw):
        return None
    # end if
    return pts_raw / fps
# end def


def estimate_gop_n(pts_raw, eof_elapsed_s, open_latency_s, fps=FPS, gop_s=GOP_S, grid_tol_s=GRID_TOL_S, max_n=MAX_PLAUSIBLE_N):
    """Estimate keyframe index N from raw CAP_PROP_PTS, EOF time, or open latency."""
    if not math.isfinite(gop_s) or gop_s <= 0.0:
        raise ValueError(f"gop_s must be finite and positive, got {gop_s!r}")
    # end if
    if not math.isfinite(grid_tol_s) or grid_tol_s < 0.0:
        raise ValueError(f"grid_tol_s must be finite and non-negative, got {grid_tol_s!r}")
    # end if
    if max_n < 0:
        raise ValueError(f"max_n must be non-negative, got {max_n!r}")
    # end if

    pts_s = pts_to_seconds(pts_raw, fps)
    if pts_s is not None and pts_s < 0.0:
        return 0, "pts_off_grid", True
    # end if
    if pts_s is not None and pts_s > 0.01:
        n = round(pts_s / gop_s)
        residual = abs(pts_s - n * gop_s)
        if n <= max_n and residual <= grid_tol_s:
            return n, "pts", False
        # end if
        return 0, "pts_off_grid", True
    # end if

    for source, elapsed_s in (("eof_elapsed", eof_elapsed_s), ("open_latency", open_latency_s)):
        if elapsed_s is not None and math.isfinite(elapsed_s) and elapsed_s >= 0.0:
            n = round(elapsed_s / gop_s)
            if n > max_n:
                return 0, f"{source}_out_of_range", True
            # end if
            residual = abs(elapsed_s - n * gop_s)
            return n, source, residual > (0.5 * gop_s - grid_tol_s)
        # end if
    # end for

    return 0, "unavailable", True
# end def


def apply_conservative_offset(raw_n, source, ambiguous):
    """Apply a nonzero GOP shift only when confirmed on the CAP_PROP_PTS grid."""
    if ambiguous or source != "pts":
        return 0
    # end if
    return raw_n
# end def


def set_style():
    plt.style.use("default")
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": "#999999",
            "xtick.color": INK,
            "ytick.color": INK,
        }
    )
# end def


def draw_cover():
    width, height, dpi = 1200, 630, 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)

    def pt(pixels):
        return pixels * 72 / dpi
    # end def

    def write(x, y, text, pixels, **kwargs):
        kwargs.setdefault("va", "center")
        fig.text(x / width, 1 - y / height, text, fontsize=pt(pixels), **kwargs)
    # end def

    # Keep all visual elements inside x=[144, 1056] so 12% side-crop on cards is safe.
    write(154, 112, "RTSP Reconnect Clock Drift", 46, fontweight="bold")
    write(154, 162, "GOP = 250 frames (8.333 s at 30 fps)  |  reconnect at N = 1", 22, color=MUTED)

    # Top timeline panel (true stream clock + naive shift)
    ax = fig.add_axes((154 / width, 1 - 418 / height, 552 / width, 200 / height))
    ax.set_xlim(-2, 70)
    ax.set_ylim(-0.3, 2.35)
    ax.axis("off")

    # Event window [-2, +5] around 60.0 s -> [58, 65]
    ax.add_patch(Rectangle((58, 0.05), 7, 2.05, color="#dff2ec", lw=0, zorder=0))
    ax.axvline(60, ymin=0.04, ymax=0.92, color=TEAL, lw=1.6, ls="--", zorder=1)
    ax.text(61.5, 2.15, "Event\n58–65 s", ha="center", va="bottom", fontsize=pt(15), color=TEAL, fontweight="bold")

    # Row 1: True stream clock
    ax.plot([0, 68], [1.45, 1.45], color="#98a2b3", lw=2.2, zorder=1)
    for k, label in ((0, "0.0 s"), (1, "8.3 s"), (2, "16.7 s")):
        x = k * GOP_S
        color = BLUE if k == 1 else "#667085"
        ax.scatter([x], [1.45], s=95, color=color, zorder=3)
        ax.text(x, 1.67, f"N={k}", ha="center", va="bottom", fontsize=pt(15), color=color, fontweight="bold" if k == 1 else "normal")
        ax.text(x, 1.24, label, ha="center", va="top", fontsize=pt(13), color=MUTED)
    # end for
    ax.scatter([60.0], [1.45], s=140, color=TEAL, zorder=4)
    ax.text(
        60.0, 1.21, "60.0 s", ha="center", va="top", fontsize=pt(13), color=TEAL,
        fontweight="bold", bbox={"facecolor": "#dff2ec", "edgecolor": "none", "pad": 1.2}, zorder=5,
    )
    ax.text(0, 1.98, "True stream clock (PTS grid)", ha="left", va="bottom", fontsize=pt(17), fontweight="bold", color=INK)

    # Row 2: Naive reset to t = 0 at N = 1
    ax.plot([0, 59.7], [0.42, 0.42], color="#d0d5dd", lw=2.2, zorder=1)
    ax.scatter([0], [0.42], s=95, color=ORANGE, zorder=3)
    ax.text(0, 0.21, "t=0 (wrong)", ha="left", va="top", fontsize=pt(13), color=ORANGE, fontweight="bold")
    naive_x = 60.0 - GOP_S
    ax.scatter([naive_x], [0.42], s=140, color=ORANGE, marker="D", zorder=4)
    ax.text(naive_x, 0.21, "51.7 s (MISS)", ha="center", va="top", fontsize=pt(13), color=ORANGE, fontweight="bold")
    ax.text(0, 0.78, "Naive clock (reset to 0)", ha="left", va="bottom", fontsize=pt(17), fontweight="bold", color=INK)

    # Shift arrow
    arrow = FancyArrowPatch(
        (59.6, 1.38), (naive_x + 0.5, 0.50),
        arrowstyle="-|>", mutation_scale=15, lw=2.0, color=ORANGE,
        connectionstyle="arc3,rad=0.18", zorder=5,
    )
    ax.add_patch(arrow)
    ax.text(53.0, 0.94, "-8.333 s", ha="right", va="center", fontsize=pt(16), color=ORANGE, fontweight="bold")

    # Right summary card (inside x=1052)
    card = FancyBboxPatch(
        (736 / width, 1 - 454 / height), 314 / width, 240 / height,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor="#f8fafc", edgecolor="#d0d5dd", lw=1.4,
        transform=fig.transFigure, zorder=1,
    )
    fig.add_artist(card)
    write(760, 242, "Alert Timestamp Error", 21, fontweight="bold", color=INK)

    summary_rows = (
        ("Naive t = 0", "-8.333 s", ORANGE, "MISS"),
        ("Cold open delay", "+8.333 s", BLUE, "MISS"),
        ("PTS grid snap", "0.000 s", TEAL, "HIT"),
    )
    for idx, (label, val, col, tag) in enumerate(summary_rows):
        y = 304 + idx * 56
        write(760, y - 10, label, 16, color="#344054")
        write(1028, y - 10, val, 19, ha="right", fontweight="bold", color=col)
        write(1028, y + 14, tag, 13, ha="right", fontweight="bold", color=col)
        if idx < 2:
            fig.add_artist(
                Rectangle(
                    (760 / width, 1 - (y + 28) / height), 268 / width, 1.2 / height,
                    color="#e4e7ec", lw=0, transform=fig.transFigure, zorder=2,
                )
            )
        # end if
    # end for

    # Footer caption (stays cleanly inside x=[144, 1056] for card side-crop safety)
    write(154, 514, "Synthetic 30 fps stream  ·  window [-2 s, +5 s]  ·  0/50 errors (PTS on N>0, latency on N=0)", 17.5, color=MUTED)
    return fig
# end def


def draw_chart():
    # Five scenarios matching the post: four uniform GOP=250 cases plus one
    # mixed-GOP 90 failure when GOP=250 recovery is mistakenly forced on.
    scenarios = [
        ("Warm start\n(N=0, 1.4 s)", 0.0, 0.0, None, 1.4, GOP_S),
        ("Reconnect\n(N=1, 8.9 s)", GOP_S, 248.0, 8.8, 8.9, GOP_S),
        ("Cold start\n(N=1, 13.3 s)", GOP_S, 248.0, None, 13.3, GOP_S),
        ("Late rejoin\n(N=2, 17.2 s)", 2 * GOP_S, 498.0, 17.1, 17.2, GOP_S),
        ("Mixed GOP 90\n(3.0 s, 4.4 s delay)", 90 / FPS, None, None, 4.4, GOP_S),
    ]

    naive_errs, lat_errs, policy_errs = [], [], []
    for _label, true_origin_s, pts_raw, eof_s, lat_s, assumed_gop_s in scenarios:
        naive_errs.append(0.0 - true_origin_s)
        lat_n = round(lat_s / assumed_gop_s)
        lat_errs.append(lat_n * assumed_gop_s - true_origin_s)
        raw_n, src, ambig = estimate_gop_n(pts_raw, eof_s, lat_s, fps=FPS, gop_s=assumed_gop_s)
        applied_n = apply_conservative_offset(raw_n, src, ambig)
        policy_errs.append(applied_n * assumed_gop_s - true_origin_s)
    # end for

    fig = plt.figure(figsize=(8.0, 4.7), dpi=200)
    ax = fig.add_axes((0.105, 0.175, 0.865, 0.72))

    # Tolerance band [-2, +5] s
    ax.axhspan(-2.0, 5.0, color="#dff2ec", alpha=0.85, zorder=0, label="Valid window [-2 s, +5 s]")
    ax.axhline(0.0, color="#667085", lw=1.0, zorder=1)

    x = np.arange(len(scenarios))
    bar_w = 0.25
    b1 = ax.bar(x - bar_w, naive_errs, width=bar_w, color=ORANGE, edgecolor="none", label="Naive t=0 reset", zorder=3)
    b2 = ax.bar(x, lat_errs, width=bar_w, color=BLUE, edgecolor="none", label="Open-latency (assumed GOP 250)", zorder=3)
    b3 = ax.bar(x + bar_w, policy_errs, width=bar_w, color=TEAL, edgecolor="none", label="PTS grid + conservative policy", zorder=3)

    # Annotate nonzero bars and key zero markers cleanly.
    for bars, color in ((b1, ORANGE), (b2, BLUE), (b3, TEAL)):
        for bar in bars:
            val = bar.get_height()
            cx = bar.get_x() + bar.get_width() / 2
            if abs(val) >= 0.2:
                va = "bottom" if val > 0 else "top"
                dy = 0.45 if val > 0 else -0.45
                ax.text(cx, val + dy, f"{val:+.1f}", ha="center", va=va, fontsize=7.5, color=color, fontweight="bold")
            else:
                ax.plot([cx], [0.0], marker="o", ms=3.8, color=color, zorder=4)
            # end if
        # end for
    # end for

    # Vertical divider separating uniform GOP=250 scenarios from the mixed-GOP hazard
    ax.axvline(3.5, color="#98a2b3", lw=1.0, ls=":", zorder=2)
    ax.text(3.60, 10.6, "Mixed-GOP\nhazard*", ha="left", va="top", fontsize=7.8, color="#475467", fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([s[0] for s in scenarios], fontsize=8.6)
    ax.set_ylim(-20.0, 11.5)
    ax.set_yticks([-16.7, -8.3, -2.0, 0.0, 5.0, 8.3])
    ax.set_yticklabels(["-16.7", "-8.3", "-2.0", "0.0", "+5.0", "+8.3"], fontsize=8.8)
    ax.set_ylabel("Timestamp error (seconds)", fontsize=10.2)
    ax.set_title("Timestamp Error Across Reconnect Scenarios (30 fps, assumed GOP = 250)", fontsize=11.2, fontweight="bold", pad=12)
    ax.grid(True, axis="y", color=GRID, lw=0.75, zorder=0)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", fontsize=7.8, frameon=True, facecolor="white", edgecolor="#e4e7ec", ncol=2)

    fig.text(
        0.105, 0.020,
        "*Mixed GOP 90 hazard: joining at frame 90 (3.0 s) with missing PTS and 4.4 s delay makes forced GOP-250 rounding\n"
        " snap to N=1 (250/30 ≈ 8.3 s, +5.3 s overshoot); conservative policy rejects ambiguous fallback (holds N=0, -3.0 s).",
        fontsize=7.1, color=MUTED, va="bottom", linespacing=1.35,
    )
    return fig
# end def


def save(fig, name):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    path = OUTPUT_DIR / name
    Image.open(buffer).convert("RGB").save(path, format="WEBP", quality=85, method=6)
    size_kb = path.stat().st_size / 1024
    print(f"wrote {path.relative_to(ROOT)} ({size_kb:.1f} KiB)")
# end def


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    set_style()
    save(draw_cover(), "cover.webp")
    save(draw_chart(), "gop-clock-drift.webp")
# end def


if __name__ == "__main__":
    main()
# end if
