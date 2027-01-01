#!/usr/bin/env python3
"""Draw the cover of the skull-mask post.

Run from the repository root:

    python3 tools/figures/skull_mask_cover.py

Output: assets/img/posts/skull-mask/cover.webp
Needs Matplotlib and Pillow (drawn with Matplotlib 3.11.0 and Pillow 12.2.0).

This is an original drawing made of ellipses, arrows and text: a schematic of
the steps the post describes, not to scale and not MRI data. It reads no image
and processes none. The number on it is the one the post reports.
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Rectangle
from PIL import Image

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "assets/img/posts/skull-mask/cover.webp"
)

WIDTH, HEIGHT, DPI = 1200, 630, 200

# The home-page card crops the sides, so everything stays between these two.
# A 237x196 card shows 219..981; with a scrollbar it is about 230 px wide.
SAFE_LEFT, SAFE_RIGHT = 231, 969

INK = "#111111"
MUTED = "#666666"
RED = "#c93232"
ARROW = "#999999"

PANEL_LEFT, PANEL_TOP = 231, 116
PANEL_WIDTH, PANEL_HEIGHT, PANEL_GAP = 156, 196, 38

# Full widths and heights of the ellipses, the same head in every panel.
SCALP = (136, 168)
SKULL = (116, 146)
BRAIN = (96, 122)
MASK = (112, 142)  # larger than the brain, still inside the scalp ring
VENTRICLE = (13, 38)

BLACK, WHITE = "#000000", "#ffffff"

# (caption lines, [(ellipse size, grey), ...], grey of the two inner spots)
PANELS = [
    (
        ("input", "slice"),
        [(SCALP, "#e4e4e4"), (SKULL, "#2b2b2b"), (BRAIN, "#8c8c8c")],
        "#3c3c3c",
    ),
    (
        ("Otsu", "threshold"),
        [(SCALP, WHITE), (SKULL, BLACK), (BRAIN, WHITE)],
        BLACK,
    ),
    (("largest", "component"), [(BRAIN, WHITE)], BLACK),
    (("dilate,", "fill holes"), [(MASK, WHITE)], None),
]


def draw():
    plt.style.use("default")
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(WIDTH / DPI, HEIGHT / DPI), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis("off")

    def text(x, y, string, px, color=INK, ha="center", **kwargs):
        """Text whose size is given in pixels of the output file."""
        ax.text(
            x, y, string, fontsize=px * 72 / DPI, color=color, ha=ha,
            va="center", **kwargs,
        )

    def ellipse(x, y, size, color, angle=0):
        ax.add_patch(
            Ellipse((x, y), *size, angle=angle, facecolor=color, linewidth=0)
        )

    text(WIDTH / 2, 62, "Classical Skull Mask", 54, fontweight="bold")

    cy = PANEL_TOP + PANEL_HEIGHT / 2
    for index, (caption, shapes, spot) in enumerate(PANELS):
        left = PANEL_LEFT + index * (PANEL_WIDTH + PANEL_GAP)
        cx = left + PANEL_WIDTH / 2
        ax.add_patch(
            Rectangle(
                (left, PANEL_TOP), PANEL_WIDTH, PANEL_HEIGHT,
                facecolor=BLACK, linewidth=0,
            )
        )
        for size, color in shapes:
            ellipse(cx, cy, size, color)
        if spot:
            ellipse(cx - 10, cy, VENTRICLE, spot, angle=-18)
            ellipse(cx + 10, cy, VENTRICLE, spot, angle=18)
        for line, string in enumerate(caption):
            text(cx, 346 + 36 * line, string, 30)
        if index:
            ax.annotate(
                "", xy=(left - 5, cy), xytext=(left - PANEL_GAP + 5, cy),
                arrowprops=dict(arrowstyle="-|>", color=ARROW, lw=1.4,
                                shrinkA=0, shrinkB=0),
            )

    text(WIDTH / 2, 456, "IoU 0.9795 on 5 tuned slices", 40,
         fontweight="bold")
    text(WIDTH / 2, 508, "no external validation", 34, color=RED)
    text(WIDTH / 2, 576, "schematic, not to scale, not MRI data", 28,
         color=MUTED, style="italic")
    return fig


def check_layout(fig):
    """Fail if a text or panel leaves the safe area or a text overlaps."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax = fig.axes[0]
    texts = [t for t in ax.texts if t.get_text()]
    boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in texts]
    panels = [
        p.get_window_extent(renderer)
        for p in ax.patches
        if isinstance(p, Rectangle)
    ]
    for box in panels:
        assert SAFE_LEFT <= box.x0 and box.x1 <= SAFE_RIGHT, box
    for index, (string, box) in enumerate(boxes):
        assert SAFE_LEFT <= box.x0 and box.x1 <= SAFE_RIGHT, (string, box)
        for other, second in boxes[index + 1:]:
            assert not box.overlaps(second), (string, other)
        for panel in panels:
            assert not box.overlaps(panel), (string, panel)


def main():
    fig = draw()
    check_layout(fig)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    Image.open(buffer).convert("RGB").save(OUTPUT, format="WEBP", quality=85, method=6)
    print(f"wrote {OUTPUT.relative_to(Path(__file__).resolve().parents[2])}")


if __name__ == "__main__":
    main()
