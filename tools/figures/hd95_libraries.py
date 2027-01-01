#!/usr/bin/env python3
"""Draw the two images of the post on HD95 in MedPy and MONAI.

Run from the repository root:

    python3 tools/figures/hd95_libraries.py

Output: cover.webp and hd95-vs-blob-size.webp in
assets/img/posts/hd95-medpy-monai/
Needs NumPy, SciPy, Matplotlib and Pillow (drawn with NumPy 2.4.6,
SciPy 1.17.1, Matplotlib 3.11.2 and Pillow 13.0.0).

The masks are synthetic: a true ball of radius 20 mm on a grid of 1 mm voxels,
and the same ball plus one false blob. The script computes the two HD95 formulas
with SciPy and NumPy. The max formula, used by MONAI, takes the larger of the two directed
percentiles. The joined formula, used by MedPy, takes one percentile of both
lists together. The DeepMind value on the cover is not computed here. It is the
value surface-distance printed for the same pair.
"""

import io
from functools import lru_cache
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from PIL import Image
from scipy.ndimage import binary_erosion, distance_transform_edt

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/hd95-medpy-monai"

GRID_SIZE = 96
TRUE_CENTER, TRUE_RADIUS = (40, 40, 40), 20
BLOB_CENTER, BLOB_RADIUS = (80, 80, 80), 5
DEEPMIND_HD95 = 45.03  # surface-distance, commit ab4f900, radius 5 blob

BLUE = "#2a78d6"
ORANGE = "#eb6834"
BALL = "#7f97b8"
INK = "#222222"
GRID = "#e4e4e4"
BAND = "#ececec"


@lru_cache(maxsize=None)
def ball(center, radius):
    grid = np.indices((GRID_SIZE,) * 3)
    return sum((axis - c) ** 2 for axis, c in zip(grid, center)) <= radius**2
# end def


def surface(mask):
    """Voxels of the mask that one erosion removes."""
    return mask & ~binary_erosion(mask)
# end def


def hd95_both(pred, truth):
    """Return the HD95 of the max formula and of the joined formula."""
    pred_surface, true_surface = surface(pred), surface(truth)
    a = distance_transform_edt(~true_surface)[pred_surface]
    b = distance_transform_edt(~pred_surface)[true_surface]
    larger = max(np.percentile(a, 95), np.percentile(b, 95))
    joined = np.percentile(np.concatenate([a, b]), 95)
    return float(larger), float(joined)
# end def


def sweep():
    """Blob surface in % of the true surface and both HD95 values per blob."""
    truth = ball(TRUE_CENTER, TRUE_RADIUS)
    true_voxels = surface(truth).sum()
    rows, seen = [], set()
    for radius in np.round(np.arange(2.0, 9.01, 0.1), 1):
        blob = ball(BLOB_CENTER, float(radius))
        # Balls around one center are nested: same voxel count, same mask.
        if blob.sum() in seen:
            continue
        # end if
        seen.add(blob.sum())
        share = 100.0 * surface(blob).sum() / true_voxels
        rows.append((share, *hd95_both(truth | blob, truth)))
    # end for
    return np.array(rows)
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
    truth = ball(TRUE_CENTER, TRUE_RADIUS)
    blob = ball(BLOB_CENTER, BLOB_RADIUS)
    larger, joined = hd95_both(truth | blob, truth)

    width, height, dpi = 1200, 630, 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)

    def points(pixels):
        return pixels * 72 / dpi
    # end def

    def write(x, y, text, pixels, **kwargs):
        """Text at (x, y) in image pixels, y counted from the top."""
        kwargs.setdefault("va", "center")
        fig.text(x / width, 1 - y / height, text, fontsize=points(pixels), **kwargs)
    # end def

    # The home-page card trims about 12% from each side, so everything stays
    # between x = 144 and x = 1056.
    size, top = 250, 180
    low, high = 14, 90  # voxel range shown in both panels, on both axes
    panels = (
        (146, "True mask", [(truth, BALL)]),
        (408, "Predicted mask", [(truth, BALL), (blob, ORANGE)]),
    )
    for left, title, parts in panels:
        write(left + size / 2, top - 38, title, 32, ha="center")
        ax = fig.add_axes(
            (left / width, 1 - (top + size) / height, size / width, size / height)
        )
        for mask, color in parts:
            # Silhouette: the mask projected along the third axis.
            ax.contourf(mask.any(axis=2).T, levels=[0.5, 1.5], colors=[color])
        # end for
        ax.set_xlim(low, high)
        ax.set_ylim(low, high)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color("#c4c4c4")
            spine.set_linewidth(points(2))
        # end for
    # end for

    # Label of the false blob under the right panel, keyed by an orange square.
    fig.add_artist(
        Rectangle(
            (430 / width, 1 - 482 / height), 24 / width, 24 / height,
            color=ORANGE, lw=0, transform=fig.transFigure,
        )
    )
    write(466, 470, "false blob,", 32)
    write(466, 511, "45 mm away", 32)

    write(690, 222, "HD95", 84, fontweight="bold", va="baseline")
    write(1054, 222, "in mm", 32, ha="right", va="baseline")
    rows = (("MedPy", joined), ("MONAI", larger), ("DeepMind", DEEPMIND_HD95))
    for row, (library, value) in enumerate(rows):
        y = 296 + 75 * row
        write(690, y, library, 38)
        write(1054, y, f"{value:.2f}", 38, ha="right", fontweight="bold")
    # end for
    return fig
# end def


def draw_chart():
    rows = sweep()
    share, larger, joined = rows.T
    low_limit, high_limit = 100 / 19, 200 / 19

    fig = plt.figure(figsize=(7.2, 4.3), dpi=200)
    ax = fig.add_axes((0.092, 0.135, 0.875, 0.835))
    pixel = 72 / 200  # one image pixel in points

    ax.add_patch(
        Rectangle(
            (low_limit, 0), high_limit - low_limit, 1, color=BAND, lw=0,
            transform=ax.get_xaxis_transform(), zorder=0,
        )
    )
    ax.text(
        (low_limit + high_limit) / 2 + 0.15, 25, "joined formula\nstill gives 0",
        ha="center", va="center", fontsize=11.5,
    )
    for limit in (low_limit, high_limit):
        ax.text(
            limit, 58, f"{limit:.1f}%", ha="center", va="center", fontsize=10,
        )
    # end for

    # The joined formula is drawn first with larger squares, so that both series
    # stay visible where they are both zero.
    series = (
        (joined, ORANGE, "s", 6.6, 3),
        (larger, BLUE, "o", 4.4, 4),
    )
    for values, color, marker, marker_size, order in series:
        # Leave the line open at the jump: no value lies in between.
        jumps = np.flatnonzero(np.diff(values > 0)) + 1
        for part in np.split(np.arange(len(values)), jumps):
            ax.plot(
                share[part], values[part], color=color, marker=marker,
                ms=marker_size, mew=0, lw=2 * pixel, zorder=order,
                clip_on=False,
            )
        # end for
    # end for

    # Circles around the two values of the example (blob radius 5 mm).
    truth = ball(TRUE_CENTER, TRUE_RADIUS)
    blob = ball(BLOB_CENTER, BLOB_RADIUS)
    example = 100.0 * surface(blob).sum() / surface(truth).sum()
    ax.plot(
        [example, example], hd95_both(truth | blob, truth), ls="none", marker="o",
        ms=12, mfc="none", mec=INK, mew=1.1, zorder=5, clip_on=False,
    )
    ax.text(example + 0.35, 42.4, "the example", va="center", fontsize=10)

    # The names used in the post. Each label sits next to its line and between
    # two grid lines.
    for y, name in ((56.6, "max formula (MONAI)"), (42.6, "joined formula (MedPy)")):
        ax.text(20, y, name, ha="right", va="center", fontsize=11.5)
    # end for

    ax.set_xlim(0, 20)
    ax.set_ylim(-2.2, 62)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_yticks(range(0, 61, 10))
    ax.set_xlabel("surface of the false blob (% of the true surface)")
    ax.set_ylabel("HD95 (mm)")
    ax.grid(True, axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=5)
    ax.spines[["top", "right"]].set_visible(False)
    return fig
# end def


def save(fig, name):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    path = OUTPUT_DIR / name
    Image.open(buffer).convert("RGB").save(path, format="WEBP", quality=85, method=6)
    print(f"wrote {path.relative_to(ROOT)}")
# end def


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    set_style()
    save(draw_cover(), "cover.webp")
    save(draw_chart(), "hd95-vs-blob-size.webp")
# end def


if __name__ == "__main__":
    main()
# end if
