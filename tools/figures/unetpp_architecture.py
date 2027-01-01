#!/usr/bin/env python3
"""Draw the UNet++ node grid used by the UNet++ paper review.

Run from the repository root:

    python3 tools/figures/unetpp_architecture.py

Output: assets/img/posts/paper-reviews/unetpp-arch.webp
Needs Matplotlib and Pillow (drawn with Matplotlib 3.11.0 and Pillow 12.2.0).

This is an original drawing. The connections follow Eq. 1 of Zhou et al.,
"UNet++: Redesigning Skip Connections to Exploit Multiscale Features in Image
Segmentation", arXiv:1912.05074, and the deep-supervision outputs follow the
text below it (nodes X^{0,1} to X^{0,4}).
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.path import Path as MplPath
from PIL import Image

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "assets/img/posts/paper-reviews/unetpp-arch.webp"
)

DEPTH = 4

# The canvas is 1600 x 840 pixels (40:21, the ratio the theme uses for covers).
# Coordinates below are pixels with the origin at the top left. The home-page
# card cuts up to 18% from each side, so the drawing stays near the middle.
WIDTH, HEIGHT, DPI = 1600, 840, 200
X0, DX = 352, 217
Y0, DY = 190, 140
NODE_W, NODE_H = 118, 72
OUTPUT_Y = 52

INK = "#222222"
ENCODER_FILL = "#dcdcdc"
DOWN = "#b4530a"
UP = "#1d5fae"
SKIP = "#16796a"
SUPERVISION = "#7a2f8f"


def center(i, j):
    """Pixel position of node X^{i,j}: depth i goes down, j goes right."""
    return X0 + j * DX, Y0 + i * DY


def nodes():
    return [(i, j) for i in range(DEPTH + 1) for j in range(DEPTH + 1 - i)]


def inputs(i, j):
    """Inputs of node X^{i,j} as Eq. 1 of the paper defines them."""
    if j == 0:
        return [("down", (i - 1, 0))] if i > 0 else []
    skips = [("skip", (i, k)) for k in range(j)]
    return skips + [("up", (i + 1, j - 1))]


def arrow(ax, start, end, color, width=1.7, style="solid"):
    ax.add_patch(
        FancyArrowPatch(
            start, end, arrowstyle="-|>", mutation_scale=11, lw=width,
            color=color, linestyle=style, shrinkA=0, shrinkB=0, zorder=3,
        )
    )


def arc(ax, start, end, rise, color):
    """A connection that leaves a node upwards and drops into a later one."""
    (xs, ys), (xe, ye) = start, end
    lift = ys - rise / 0.75
    path = MplPath(
        [(xs, ys), (xs + 0.16 * (xe - xs), lift), (xe - 0.16 * (xe - xs), lift), (xe, ye)],
        [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4],
    )
    ax.add_patch(
        FancyArrowPatch(
            path=path, arrowstyle="-|>", mutation_scale=11, lw=1.5,
            color=color, zorder=2,
        )
    )


def box(ax, x, y, w, h, fill, edge, width=1.4):
    ax.add_patch(
        FancyBboxPatch(
            (x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=14",
            facecolor=fill, edgecolor=edge, lw=width, zorder=4,
        )
    )


def draw_edge(ax, kind, source, target):
    sx, sy = center(*source)
    tx, ty = center(*target)
    top, bottom = NODE_H / 2, NODE_H / 2
    if kind == "down":
        arrow(ax, (sx - 20, sy + bottom), (tx - 20, ty - top), DOWN, width=2.2)
    elif kind == "up":
        arrow(ax, (sx + 40, sy - top), (tx - 40, ty + bottom), UP, width=2.2)
    elif target[1] - source[1] == 1:
        arrow(ax, (sx + NODE_W / 2, sy), (tx - NODE_W / 2, ty), SKIP, width=1.5)
    else:
        span = target[1] - source[1]
        # Longer connections rise higher and land further left on the target.
        arc(
            ax,
            (sx + 4 + 5 * span, sy - top),
            (tx + 8 - 12 * span, ty - top),
            8 + 14 * span,
            SKIP,
        )


def draw():
    plt.style.use("default")
    plt.rcParams.update({"font.family": "DejaVu Sans", "mathtext.fontset": "dejavusans"})
    fig = plt.figure(figsize=(WIDTH / DPI, HEIGHT / DPI), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis("off")

    for i, j in nodes():
        for kind, source in inputs(i, j):
            draw_edge(ax, kind, source, (i, j))
        x, y = center(i, j)
        box(ax, x, y, NODE_W, NODE_H, ENCODER_FILL if j == 0 else "white", INK)
        ax.text(
            x, y + 2, rf"$X^{{{i},{j}}}$", ha="center", va="center",
            fontsize=16, color=INK, zorder=5,
        )

    # Deep supervision: one output on each of X^{0,1} .. X^{0,4}.
    for j in range(1, DEPTH + 1):
        x, y = center(0, j)
        arrow(
            ax, (x + 34, y - NODE_H / 2), (x + 34, OUTPUT_Y + 28), SUPERVISION,
            width=2.0, style=(0, (3, 1.5)),
        )
        box(ax, x + 4, OUTPUT_Y, 168, 56, "white", SUPERVISION, width=1.8)
        ax.text(
            x + 4, OUTPUT_Y + 1, f"output {j}", ha="center", va="center",
            fontsize=12.5, color=SUPERVISION, zorder=5,
        )

    # Title and legend in the empty part of the grid.
    ax.text(890, 440, "UNet++", fontsize=24, fontweight="bold", color=INK, va="center")
    entries = [
        (DOWN, "solid", 2.2, "down-sampling"),
        (UP, "solid", 2.2, "up-sampling"),
        (SKIP, "solid", 1.5, "dense skip"),
        (SUPERVISION, (0, (3, 1.5)), 2.0, "deep supervision"),
    ]
    y = 515
    for color, style, width, label in entries:
        ax.add_line(Line2D((892, 946), (y, y), color=color, lw=width, ls=style))
        ax.plot([946], [y], marker=">", ms=5.5, color=color)
        ax.text(968, y + 1, label, fontsize=13, color=INK, va="center")
        y += 58
    box(ax, 919, y, 56, 36, ENCODER_FILL, INK)
    ax.text(968, y + 1, r"encoder ($j=0$)", fontsize=13, color=INK, va="center")
    return fig


def main():
    fig = draw()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    Image.open(buffer).convert("RGB").save(OUTPUT, format="WEBP", quality=85, method=6)
    print(f"wrote {OUTPUT.relative_to(Path(__file__).resolve().parents[2])}")


if __name__ == "__main__":
    main()
