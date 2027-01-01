#!/usr/bin/env python3
"""Draw the repetition-factor chart of the data-contamination review.

Run from the repository root:

    python3 tools/figures/contamination_repetition.py

Output: assets/img/posts/paper-reviews/contamination-factor.webp
Needs Matplotlib and Pillow (drawn with Matplotlib 3.11.0 and Pillow 12.2.0).

This is an original chart. The numbers are the values printed in Fig. 1 of
Jiang et al., "Investigating Data Contamination for Pre-training Language
Models", arXiv:2401.06059v1. CNN/DM shows ROUGE-1 only.
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from PIL import Image

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "assets/img/posts/paper-reviews/contamination-factor.webp"
)

# Contamination factor: how many times the evaluation data is in the corpus.
FACTORS = [0, 1, 3, 5, 10, 20]

# (panel title, ground-truth values, text values, y range)
PANELS = [
    (
        "SST-2: accuracy (%)",
        [45.1, 51.41, 54.67, 54.43, 50.97, 46.41],
        [45.1, 55.66, 56.8, 55.73, 53.18, 54.38],
        (40, 59),
    ),
    (
        "SQuAD: F1",
        [8.8, 11.24, 11.33, 11.73, 10.4, 10.79],
        [8.8, 9.67, 9.37, 10.41, 9.65, 6.15],
        (5, 12.5),
    ),
    (
        "CNN/DM: ROUGE-1",
        [24.98, 28.7, 30.45, 31.14, 32.48, 33.88],
        [24.98, 27.03, 25.99, 25.5, 26.53, 25.09],
        (21, 35.5),
    ),
    (
        "MMLU: accuracy (%)",
        [22.8, 23.0, 23.2, 23.9, 24.3, 23.0],
        [22.8, 23.0, 23.1, 23.4, 23.3, 23.4],
        (22.1, 24.6),
    ),
]

GROUND_TRUTH = "#2a78d6"
TEXT_ONLY = "#eb6834"
INK = "#333333"
GRID = "#e4e4e4"


def draw():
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
    # 8 x 4.2 inch at 200 dpi = 1600 x 840 pixels. The file is also the post's
    # cover, which the theme crops to 40:21, so keep this aspect ratio. The
    # home-page card trims about 12% from each side, hence the wide margins.
    fig, axes = plt.subplots(2, 2, figsize=(8, 4.2), dpi=200)
    fig.subplots_adjust(
        left=0.175, right=0.87, top=0.83, bottom=0.135, wspace=0.2, hspace=0.52
    )
    x = range(len(FACTORS))

    for ax, (title, ground_truth, text, y_range) in zip(axes.flat, PANELS):
        ax.plot(
            x, ground_truth, color=GROUND_TRUTH, lw=2, marker="o", ms=6,
            label="Ground-truth contamination", zorder=3,
        )
        ax.plot(
            x, text, color=TEXT_ONLY, lw=2, ls=(0, (4, 1.6)), marker="s", ms=5.5,
            label="Text contamination", zorder=4,
        )
        # Selective value labels: the shared baseline and both values at 20.
        ax.annotate(
            str(ground_truth[0]), (0, ground_truth[0]), xytext=(3, -7),
            textcoords="offset points", ha="left", va="top", fontsize=10,
        )
        for values in (ground_truth, text):
            ax.annotate(
                str(values[-1]), (len(FACTORS) - 1, values[-1]),
                xytext=(7, 0), textcoords="offset points", ha="left",
                va="center", fontsize=10,
            )
        ax.set_title(title, fontsize=11.5, loc="left", pad=6)
        ax.set_xticks(list(x), [str(f) for f in FACTORS])
        ax.set_xlim(-0.35, len(FACTORS) - 1 + 1.35)
        ax.set_ylim(*y_range)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 5, 10]))
        ax.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=10.5)
        ax.spines[["top", "right"]].set_visible(False)

    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper center", ncols=2, frameon=False,
        fontsize=11.5, bbox_to_anchor=(0.5, 0.995), handlelength=2.8,
    )
    fig.supxlabel(
        "Contamination factor (evenly spaced, not to scale)", fontsize=11, y=0.015
    )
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
