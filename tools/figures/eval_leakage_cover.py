#!/usr/bin/env python3
"""Draw the cover of the detector evaluation self-audit post.

Run from the repository root:

    python3 tools/figures/eval_leakage_cover.py

Output: assets/img/posts/eval-leakage/cover.webp
Needs Matplotlib and Pillow (drawn with Matplotlib 3.11.0 and Pillow 12.2.0).

This is an original drawing. It computes nothing: the numbers on it are the
ones the self-audit post reports. -93% and -66% come from two different
probes, so no arrow joins them.
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from PIL import Image

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "assets/img/posts/eval-leakage/cover.webp"
)

WIDTH, HEIGHT, DPI = 1202, 607, 200

# The home-page card crops the sides, so all text stays between these two.
SAFE_LEFT, SAFE_RIGHT = 232, 970

INK = "#111111"
MUTED = "#666666"
GREEN = "#2a9d42"
RED = "#c93232"
ORANGE = "#d97706"
ARROW = "#999999"

LEFT, RIGHT = 238, 645

# (y, left lines, right lines, colour of the right side, draw an arrow)
ROWS = [
    (
        232,
        ("0.91 mAP, \u201cheld-out\u201d",),
        ("near-train", "(in-clip split)"),
        RED,
        True,
    ),
    (
        350,
        ("\u221293%, in-domain probe", "(overlaps training)"),
        ("cite instead: \u221266%", "(external probe, 6 frames)"),
        RED,
        False,
    ),
    (
        468,
        ("+0.003 mAP", "from negatives"),
        ("no measured loss", "(seed and epochs differ)"),
        ORANGE,
        True,
    ),
]


def draw():
    plt.style.use("default")
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(WIDTH / DPI, HEIGHT / DPI), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis("off")

    def text(x, y, string, px, color=INK, ha="left", **kwargs):
        """Text whose size is given in pixels of the output file."""
        ax.text(
            x, y, string, fontsize=px * 72 / DPI, color=color, ha=ha,
            va="center", **kwargs,
        )

    text(WIDTH / 2, 48, "Held-Out in Name Only", 42, ha="center",
         fontweight="bold")
    text(WIDTH / 2, 100, "what the self-audit changed", 27, color=MUTED,
         ha="center")
    text(LEFT, 162, "Reported (face value)", 25, color=MUTED,
         fontweight="bold")
    text(RIGHT, 162, "Honest", 25, color=GREEN, fontweight="bold")

    for y, left, right, color, arrow in ROWS:
        if len(left) == 1:
            text(LEFT, y, left[0], 27)
        else:
            text(LEFT, y - 17, left[0], 27)
            text(LEFT, y + 20, left[1], 24, color=MUTED)
        text(RIGHT, y - 17, right[0], 28, color=color, fontweight="bold")
        text(RIGHT, y + 20, right[1], 24, color=color)
        if arrow:
            ax.annotate(
                "", xy=(622, y), xytext=(566, y),
                arrowprops=dict(arrowstyle="-|>", color=ARROW, lw=1.4),
            )

    text(WIDTH / 2, 562, "two data leaks + one confound (seed, training length)",
         23, color=MUTED, ha="center", style="italic")
    return fig


def check_layout(fig):
    """Fail if any text leaves the safe area or overlaps another."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    texts = [t for t in fig.axes[0].texts if t.get_text()]
    boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in texts]
    for index, (string, box) in enumerate(boxes):
        assert SAFE_LEFT <= box.x0 and box.x1 <= SAFE_RIGHT, (string, box)
        for other, second in boxes[index + 1:]:
            assert not box.overlaps(second), (string, other)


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
