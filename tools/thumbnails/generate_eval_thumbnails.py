"""Light box-diagram cover thumbnails for the evaluation-rigor posts
(FID reproducibility checklist + the cross-project 'numbers eat pipelines' capstone).

License-clean: pure schematics, no dataset-derived images.
Run from the repo root: python tools/thumbnails/generate_eval_thumbnails.py
"""
import io
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from PIL import Image

# pastel palette (matches the architecture diagram aesthetic)
Y = ("#fdf2c0", "#cdb24a"); B = ("#d6e8fb", "#5a9bd4"); G = ("#d7f0d7", "#5aa85a")
O = ("#fde0c8", "#e0913a"); R = ("#fbd6d6", "#d45a5a"); P = ("#e8d6fb", "#9b5ad4"); GR = ("#ececec", "#999999")


def box(ax, x, y, w, h, text, color, fs=11, weight="bold"):
    fc, ec = color
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=1.6",
                                facecolor=fc, edgecolor=ec, linewidth=1.6))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, weight=weight, color="#222")


def arrow(ax, x1, y1, x2, y2, style="->"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle=style, color="#555", lw=1.8))


def _canvas():
    fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=100)
    fig.patch.set_facecolor("white"); ax.set_facecolor("white")
    ax.set_xlim(0, 100); ax.set_ylim(0, 56); ax.axis("off")
    return fig, ax


def fid_checklist(path):
    fig, ax = _canvas()
    ax.text(50, 52, "How to Actually Report FID", ha="center", fontsize=20, weight="bold", color="#1a1a1a")
    ax.text(50, 47, "the number only means something if every box is pinned",
            ha="center", fontsize=12, color="#666")
    # pipeline row
    box(ax, 4, 30, 18, 9, "images\n(real + fake)", B, fs=11)
    box(ax, 28, 30, 20, 9, "InceptionV3\n2048-d pool3", G, fs=11)
    box(ax, 54, 30, 18, 9, "Fréchet\ndistance", Y, fs=11)
    box(ax, 80, 30, 16, 9, "FID", O, fs=14)
    for x in (22, 48, 72):
        arrow(ax, x, 34.5, x + 6, 34.5)
    # four knobs
    knobs = [("✓ extractor", G, 6), ("✓ input pipeline", B, 30), ("✓ sampling", Y, 54), ("✓ controls", P, 78)]
    for label, color, x in knobs:
        box(ax, x, 12, 18, 7, label, color, fs=10.5)
    ax.text(50, 5, "miss one box and the number is not comparable to anything",
            ha="center", fontsize=11, style="italic", color="#444")
    buffer = io.BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0.15, facecolor="white")
    plt.close()
    buffer.seek(0)
    Image.open(buffer).convert("RGB").save(path, format="WEBP", quality=85, method=6)
    print("saved", path)


def numbers_eat_pipelines(path):
    # 1200x630 is the theme's 40:21 header. No tight bbox: the home-page card crops
    # up to 18% per side, so the text stays between x=19 and x=81.
    fig = plt.figure(figsize=(8, 4.2), dpi=150, facecolor="white")
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 100); ax.set_ylim(0, 52.5); ax.axis("off")
    ax.text(50, 46.6, "Numbers Eat Pipelines", ha="center", fontsize=24, weight="bold", color="#1a1a1a")
    ax.text(50, 41.6, "the same lesson in three domains", ha="center", fontsize=14, color="#555")
    columns = [
        ("GAN", P, "FID", "0.24", "→ ~205", "(2048-d, N=510)"),
        ("detector", B, "mAP", "0.91", "→ leaked", "split"),
        ("diffusion", Y, "val loss", "0.9425", "= two-number", "baseline"),
    ]
    for i, (domain, color, metric, value, line1, line2) in enumerate(columns):
        x = 19 + i * 21.2
        mid = x + 9.8
        box(ax, x, 33, 19.6, 6, domain, color, fs=16)
        arrow(ax, mid, 33, mid, 30.6)
        box(ax, x, 11.5, 19.6, 19, "", R)
        ax.text(mid, 27.2, metric, ha="center", va="center", fontsize=14, color="#222")
        ax.text(mid, 22.4, value, ha="center", va="center", fontsize=25, weight="bold", color="#222")
        note = line2.startswith("(")  # the settings line is set smaller and lighter
        ax.text(mid, 17.3, line1, ha="center", va="center", fontsize=13, weight="bold", color="#222")
        ax.text(mid, 13.8, line2, ha="center", va="center", fontsize=12 if note else 13,
                weight="normal" if note else "bold", color="#222")
        arrow(ax, mid, 11.5, 50 + (mid - 50) * 0.55, 9.3)
    box(ax, 22, 1.4, 56, 7.8, "trust a metric only after\nyou understand its pipeline", G, fs=14)
    buffer = io.BytesIO()
    plt.savefig(buffer, format="png", facecolor="white")
    plt.close()
    buffer.seek(0)
    Image.open(buffer).convert("RGB").save(path, format="WEBP", quality=85, method=6)
    print("saved", path)


if __name__ == "__main__":
    os.makedirs("assets/img/posts/fid-checklist", exist_ok=True)
    os.makedirs("assets/img/posts/numbers-eat-pipelines", exist_ok=True)
    fid_checklist("assets/img/posts/fid-checklist/cover.webp")
    numbers_eat_pipelines("assets/img/posts/numbers-eat-pipelines/cover.webp")
