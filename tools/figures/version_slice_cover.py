#!/usr/bin/env python3
"""Draw the cover of the post on the torchvision version check.

Run from the repository root:

    python3 tools/figures/version_slice_cover.py

Output: assets/img/posts/troubleshooting/torchvision-version-slice.webp
Needs Matplotlib and Pillow (drawn with Matplotlib 3.11.2 and Pillow 13.0.0).

The picture is text and one box. It shows the version string 0.19.1, its first
three characters, and the answer of the check float("0.1") < 0.5. The script
computes the three characters and the answer from the version string.
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "assets/img/posts/troubleshooting/torchvision-version-slice.webp"

WIDTH, HEIGHT, DPI = 1200, 630, 100

# The home-page card crops the sides, so everything stays between these two.
SAFE_LEFT, SAFE_RIGHT = 231, 969
MIN_TEXT = 26  # pixels

VERSION = "0.19.1"
HEAD, TAIL = VERSION[:3], VERSION[3:]

INK = "#222222"
RED = "#c93232"
PALE = "#c4c4c4"
BOX_FILL = "#fbeaea"


def draw():
    plt.style.use("default")
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(WIDTH / DPI, HEIGHT / DPI), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis("off")

    def write(x, y, string, pixels, **kwargs):
        """Text at (x, y) in image pixels, y counted from the top."""
        assert pixels >= MIN_TEXT, (string, pixels)
        kwargs.setdefault("color", INK)
        kwargs.setdefault("ha", "center")
        kwargs.setdefault("va", "center")
        return ax.text(x, y, string, fontsize=pixels * 72 / DPI, **kwargs)
    # end def

    def width_of(text):
        return text.get_window_extent(fig.canvas.get_renderer()).width
    # end def

    # The version in two parts. Their widths are measured first, so that the
    # box, the gap and both parts are centred as one block.
    big = dict(family="DejaVu Sans Mono", fontweight="bold", ha="left",
               va="baseline")
    head = write(0, 226, HEAD, 176, color=RED, zorder=3, **big)
    tail = write(0, 226, TAIL, 176, color=PALE, **big)
    fig.canvas.draw()
    padding, gap, line = 20, 6, 8
    box_width = width_of(head) + 2 * padding
    left = (WIDTH - box_width - gap - width_of(tail)) / 2
    head.set_x(left + padding)
    tail.set_x(left + box_width + gap)
    ax.add_patch(
        Rectangle(
            (left, 66), box_width, 200, facecolor=BOX_FILL, edgecolor=RED,
            linewidth=line * 72 / DPI,
        )
    )

    answer = float(HEAD) < 0.5
    write(WIDTH / 2, 356, f'float("{HEAD}") < 0.5', 56,
          family="DejaVu Sans Mono")
    write(WIDTH / 2, 446, str(answer), 80, family="DejaVu Sans Mono",
          fontweight="bold", color=RED)
    write(WIDTH / 2, 554, f"torchvision {VERSION} is read as {HEAD}", 38)
    return fig
# end def


def check_layout(fig):
    """Fail if a text or the box leaves the safe area or two texts overlap."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax = fig.axes[0]
    boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in ax.texts]
    for patch in ax.patches:
        box = patch.get_window_extent(renderer)
        assert SAFE_LEFT <= box.x0 and box.x1 <= SAFE_RIGHT, box
    # end for
    for index, (string, box) in enumerate(boxes):
        assert SAFE_LEFT <= box.x0 and box.x1 <= SAFE_RIGHT, (string, box)
        for other, second in boxes[index + 1:]:
            assert not box.overlaps(second), (string, other)
        # end for
    # end for
# end def


def save(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    Image.open(buffer).convert("RGB").save(OUTPUT, format="WEBP", quality=85, method=6)
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
# end def


def main():
    fig = draw()
    check_layout(fig)
    save(fig)
# end def


if __name__ == "__main__":
    main()
# end if
