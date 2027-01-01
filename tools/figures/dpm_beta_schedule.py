#!/usr/bin/env python3
"""Draw the beta-schedule chart of the 2015 diffusion paper review.

Run from the repository root:

    python3 tools/figures/dpm_beta_schedule.py

Output: assets/img/posts/paper-reviews/dpm-beta-schedule.webp
Needs NumPy, Matplotlib and Pillow (drawn with NumPy 2.5.0, Matplotlib 3.11.0
and Pillow 12.2.0).

This is an original chart. Every curve and every number on it is computed here:
the schedule Sohl-Dickstein et al. state for binomial diffusion, 1/(T-t+1); the
baseline line of their released model.py, 1/linspace(T, 2, T), without the
changes the full code makes to it; and the linear schedule of DDPM, Ho et al.
(2020), from 1e-4 to 0.02.
"""

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.transforms import blended_transform_factory
from PIL import Image

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "assets/img/posts/paper-reviews/dpm-beta-schedule.webp"
)

T = 1000

PAPER = "#2a78d6"
CODE = "#1baf7a"
DDPM = "#eb6834"
INK = "#222222"
GRID = "#e4e4e4"


def schedules():
    t = np.arange(1, T + 1)
    betas = {
        "paper": 1.0 / (T - t + 1),
        "code": 1.0 / np.linspace(T, 2, T),
        "ddpm": np.linspace(1e-4, 0.02, T),
    }
    abars = {name: np.cumprod(1.0 - beta) for name, beta in betas.items()}
    return t, betas, abars


def crossing_step(t, abar, reference):
    """Last step before the first one where abar is above the reference."""
    return int(t[np.argmax(abar > reference)]) - 1


def short(value):
    """9.94e-04 -> 9.94e-4."""
    mantissa, exponent = f"{value:.2e}".split("e")
    return f"{mantissa}e{int(exponent)}"


def end_label(ax, y, text, color):
    """Dot on the right end of a line and its value in the right margin."""
    at_edge = blended_transform_factory(ax.transAxes, ax.transData)
    ax.plot(T, y, "o", ms=5.5, color=color, clip_on=False, zorder=6)
    ax.annotate(
        text, (1.0, y), xycoords=at_edge, xytext=(6, 0),
        textcoords="offset points", ha="left", va="center", fontsize=11,
    )


def draw():
    t, betas, abars = schedules()
    cross = crossing_step(t, abars["paper"], abars["ddpm"])
    assert cross == crossing_step(t, abars["code"], abars["ddpm"])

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
    # home-page card trims about 12% from each side, so both plot areas stay
    # inside the middle.
    fig = plt.figure(figsize=(8, 4.2), dpi=200)
    left = fig.add_axes((0.13, 0.155, 0.31, 0.6))
    right = fig.add_axes((0.575, 0.155, 0.265, 0.6))

    styles = {
        "code": dict(color=CODE, lw=3.6, zorder=3),
        "paper": dict(color=PAPER, lw=1.8, ls=(0, (4, 2)), zorder=4),
        "ddpm": dict(color=DDPM, lw=2.2, zorder=2),
    }
    labels = {
        "paper": "paper as stated: 1/(T\u2212t+1)",
        "code": "released code, baseline: 1/linspace(T, 2, T)",
        "ddpm": "DDPM: linear, 1e-4 to 0.02",
    }
    lines = {}
    for name in ("code", "paper", "ddpm"):
        (lines[name],) = left.plot(t, betas[name], **styles[name])
        # A zero cannot be drawn on a log axis; it gets a cross below.
        positive = abars[name] > 0
        right.plot(t[positive], np.sqrt(abars[name][positive]), **styles[name])

    left.set_title("Noise schedule $\\beta_t$", fontsize=12, loc="left", pad=8)
    left.set_ylim(-0.03, 1.06)
    left.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "0.25", "0.5", "0.75", "1"])
    end_label(left, betas["paper"][-1], f"{betas['paper'][-1]:g}", PAPER)
    end_label(left, betas["code"][-1], f"{betas['code'][-1]:.2g}", CODE)
    end_label(left, betas["ddpm"][-1], f"{betas['ddpm'][-1]:.2g}", DDPM)

    bottom, top = 2.5e-4, 1.6
    right.set_yscale("log")
    right.set_ylim(bottom, top)
    right.set_yticks([1, 0.1, 0.01, 0.001], ["1", "0.1", "0.01", "0.001"])
    right.minorticks_off()
    right.set_title(
        "Signal retained, $\\sqrt{\\bar\\alpha_t}$ (log)", fontsize=12,
        loc="left", pad=8,
    )
    for name, color in (("code", CODE), ("ddpm", DDPM)):
        value = abars[name][-1]
        end_label(
            right, np.sqrt(value), f"$\\bar\\alpha_T$ = {short(value)}", color
        )
    assert abars["paper"][-1] == 0.0
    zero_height = bottom * 1.25
    right.plot(
        T, zero_height, "x", ms=9, mew=2.2, color=PAPER, clip_on=False, zorder=6
    )
    right.annotate(
        "$\\bar\\alpha_T$ = 0", (1.0, zero_height),
        xycoords=blended_transform_factory(right.transAxes, right.transData),
        xytext=(6, 0), textcoords="offset points", ha="left", va="center",
        fontsize=11,
    )
    right.plot(
        [cross, cross], [bottom, np.sqrt(abars["ddpm"][cross - 1])],
        color="#555555", lw=1.2, ls=":", zorder=1,
    )
    right.annotate(
        f"curves cross at t \u2248 {cross}", (cross, 2.2e-3), xytext=(6, 0),
        textcoords="offset points", ha="left", va="center", fontsize=10.5,
    )

    for ax in (left, right):
        ax.set_xlim(0, T + 12)
        ax.set_xticks([0, 250, 500, 750, 1000])
        ax.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=10.5, pad=5)
        ax.spines[["top", "right"]].set_visible(False)

    fig.legend(
        [lines[name] for name in ("paper", "code", "ddpm")],
        [labels[name] for name in ("paper", "code", "ddpm")],
        loc="upper center", ncols=2, frameon=False, fontsize=11,
        bbox_to_anchor=(0.5, 0.985), handlelength=2.6, columnspacing=1.6,
    )
    fig.supxlabel("diffusion step t", fontsize=11, y=0.018)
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
