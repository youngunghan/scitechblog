#!/usr/bin/env python3
"""Generate deterministic synthetic metrics and two WebP figures for the
event-F1 blind spot & CCTV Specificity audit post.

Run from the repository root:

    python3 tools/figures/event_f1_specificity.py

Output: cover.webp and f1-specificity-tradeoff.webp in
assets/img/posts/event-f1-blind-spot-cctv-specificity/
Needs NumPy, Matplotlib, and Pillow (drawn with Python 3.13.9,
NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0).

All scores, clips, and alarms are 100% synthetic (seed = 20261223):
40 positive 120 s clips (1 event each, window [-2 s, +10 s]) and
100 normal/hard-negative 120 s clips (12 x 10 s windows each).
"""

from __future__ import annotations

import io
import math
import random
from fractions import Fraction
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Rectangle
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/event-f1-blind-spot-cctv-specificity"

SEED = 20261223
N_POS = 40
N_NEG = 100
CLIP_LEN_S = 120
WIN_LEN_S = 10
K_WINS = CLIP_LEN_S // WIN_LEN_S
WIN_PRE_S = 2.0
WIN_POST_S = 10.0
COOLDOWN_S = 15.0
PASS_LINE = Fraction(90, 1)

BLUE = "#2a78d6"
ORANGE = "#eb6834"
TEAL = "#1f8a70"
PURPLE = "#6f42c1"
RED = "#c92a2a"
MUTED = "#667085"
INK = "#222222"
GRID = "#e4e4e4"


def f1_exact(tp: int, fp: int, fn: int) -> Fraction:
    """Return exact percentage F1 = 200*TP / (2*TP + FP + FN) as a Fraction."""
    if tp < 0 or fp < 0 or fn < 0:
        raise ValueError(f"counts must be non-negative: tp={tp}, fp={fp}, fn={fn}")
    # end if
    denom = 2 * tp + fp + fn
    return Fraction(0, 1) if denom == 0 else Fraction(200 * tp, denom)
# end def


def specificity_exact(tn: int, fp: int) -> Fraction:
    """Return exact percentage Specificity = 100*TN / (TN + FP) as a Fraction."""
    if tn < 0 or fp < 0:
        raise ValueError(f"counts must be non-negative: tn={tn}, fp={fp}")
    # end if
    denom = tn + fp
    if denom == 0:
        raise ValueError("tn + fp must be positive to compute Specificity")
    # end if
    return Fraction(100 * tn, denom)
# end def


def error_budget_at_tp(tp: int, pass_line: Fraction = PASS_LINE) -> int:
    """Return max integer (FP + FN) keeping exact F1 >= pass_line at fixed TP."""
    if tp < 0:
        raise ValueError(f"tp must be non-negative, got {tp}")
    # end if
    if pass_line <= Fraction(0, 1) or pass_line > Fraction(100, 1):
        raise ValueError(f"pass_line must be in (0, 100], got {pass_line}")
    # end if
    if tp == 0:
        return 0
    # end if
    # 200*tp / (2*tp + err) >= pass_line  <=>  err <= (200/pass_line - 2) * tp
    limit = (Fraction(200, 1) / pass_line - Fraction(2, 1)) * tp
    return limit.numerator // limit.denominator
# end def


def generate_corpus(seed: int = SEED) -> tuple[list[tuple[float, list[float]]], list[list[float]]]:
    """Generate deterministic synthetic per-second hazard scores."""
    rng = random.Random(seed)
    pos_clips: list[tuple[float, list[float]]] = []
    for _ in range(N_POS):
        gt = rng.uniform(25.0, 82.0)
        scores = [max(0.0, min(1.0, rng.gauss(0.14, 0.08))) for _ in range(CLIP_LEN_S)]
        peak_t = int(round(gt)) + rng.randint(0, 4)
        peak_val = rng.uniform(0.68, 0.94)
        if rng.random() < 0.14:
            peak_val = rng.uniform(0.46, 0.65)
        # end if
        scores[peak_t] = max(scores[peak_t], peak_val)
        if peak_t + 1 < CLIP_LEN_S:
            scores[peak_t + 1] = max(scores[peak_t + 1], peak_val - rng.uniform(0.03, 0.12))
        # end if
        # Post-event lingering score (same intrusion still clearing after cooldown)
        if rng.random() < 0.35:
            lt = peak_t + rng.randint(16, 22)
            if lt < CLIP_LEN_S:
                scores[lt] = max(scores[lt], rng.uniform(0.46, 0.62))
            # end if
        # end if
        pos_clips.append((gt, scores))
    # end for

    neg_clips: list[list[float]] = []
    for _ in range(N_NEG):
        scores = [max(0.0, min(1.0, rng.gauss(0.14, 0.08))) for _ in range(CLIP_LEN_S)]
        r = rng.random()
        n_bursts = 2 if r < 0.12 else (1 if r < 0.56 else 0)
        for _ in range(n_bursts):
            bt = rng.randrange(2, CLIP_LEN_S - 2)
            peak = rng.uniform(0.64, 0.74) if rng.random() < 0.10 else rng.uniform(0.42, 0.62)
            scores[bt] = max(scores[bt], peak)
            if bt + 1 < CLIP_LEN_S:
                scores[bt + 1] = max(scores[bt + 1], peak - rng.uniform(0.02, 0.08))
            # end if
        # end for
        neg_clips.append(scores)
    # end for
    return pos_clips, neg_clips
# end def


def emit_alarms(
    scores: list[float],
    tau: float,
    cooldown_s: float = COOLDOWN_S,
    first_only: bool = False,
) -> list[float]:
    """Emit threshold-crossing alarm timestamps with cooldown suppression."""
    if not math.isfinite(tau):
        raise ValueError(f"tau must be finite, got {tau!r}")
    # end if
    if not math.isfinite(cooldown_s) or cooldown_s < 0.0:
        raise ValueError(f"cooldown_s must be finite and non-negative, got {cooldown_s!r}")
    # end if
    alarms: list[float] = []
    last_t = -math.inf
    for t, s in enumerate(scores):
        if s >= tau and (t - last_t) >= cooldown_s:
            alarms.append(float(t))
            last_t = float(t)
            if first_only:
                break
            # end if
        # end if
    # end for
    return alarms
# end def


def evaluate_threshold(
    pos_clips: list[tuple[float, list[float]]],
    neg_clips: list[list[float]],
    tau: float,
    first_only: bool = False,
) -> dict[str, float | int]:
    """Evaluate one threshold on positive-only F1, Specificity, and pooled F1."""
    tp = fp_pos = fn = 0
    for gt, scores in pos_clips:
        alarms = emit_alarms(scores, tau, first_only=first_only)
        matched = False
        for a in alarms:
            if not matched and (gt - WIN_PRE_S) <= a <= (gt + WIN_POST_S):
                matched = True
            else:
                fp_pos += 1
            # end if
        # end for
        if matched:
            tp += 1
        else:
            fn += 1
        # end if
    # end for

    neg_fp_events = 0
    tn_clips = fp_clips = tn_wins = fp_wins = 0
    for scores in neg_clips:
        alarms = emit_alarms(scores, tau, first_only=False)
        neg_fp_events += len(alarms)
        if alarms:
            fp_clips += 1
        else:
            tn_clips += 1
        # end if
        alarm_wins = {min(K_WINS - 1, int(a) // WIN_LEN_S) for a in alarms}
        fp_wins += len(alarm_wins)
        tn_wins += K_WINS - len(alarm_wins)
    # end for

    neg_hours = len(neg_clips) * CLIP_LEN_S / 3600.0
    return {
        "tau": tau,
        "tp": tp,
        "fp_pos": fp_pos,
        "fn": fn,
        "neg_fp": neg_fp_events,
        "fp_clips": fp_clips,
        "pos_f1": float(f1_exact(tp, fp_pos, fn)),
        "clip_spec": float(specificity_exact(tn_clips, fp_clips)),
        "win_spec": float(specificity_exact(tn_wins, fp_wins)),
        "comb_f1": float(f1_exact(tp, fp_pos + neg_fp_events, fn)),
        "fa_hr": neg_fp_events / neg_hours,
    }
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


def draw_cover(pos_clips: list[tuple[float, list[float]]], neg_clips: list[list[float]]) -> plt.Figure:
    width, height, dpi = 1200, 630, 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)

    def pt(pixels: float) -> float:
        return pixels * 72 / dpi
    # end def

    def write(x: float, y: float, text: str, pixels: float, **kwargs) -> None:
        kwargs.setdefault("va", "center")
        fig.text(x / width, 1 - y / height, text, fontsize=pt(pixels), **kwargs)
    # end def

    r_cool = evaluate_threshold(pos_clips, neg_clips, 0.55, first_only=False)
    r_cap = evaluate_threshold(pos_clips, neg_clips, 0.55, first_only=True)

    # Keep all visual elements inside x=[144, 1056] for 12% card side-crop safety.
    write(154, 96, "Why F1 = 90% Still Fails", 46, fontweight="bold")
    write(154, 146, "Event-only scoring misses quiet-hour false alarms  |  tau = 0.55", 21.5, color=MUTED)

    # Left panel: horizontal bar comparison at tau = 0.55 (all text/bars inside x=[144, 1056])
    ax = fig.add_axes((278 / width, 1 - 458 / height, 452 / width, 260 / height))
    labels = [
        "Pos-Only F1\n(first_only cap)",
        "Pos-Only F1\n(cooldown 15 s)",
        "Window Spec.\n(10 s unit)",
        "Clip Spec.\n(120 s unit)",
        "Pooled F1\n(incl. normal)",
    ]
    values = [
        float(r_cap["pos_f1"]),
        float(r_cool["pos_f1"]),
        float(r_cool["win_spec"]),
        float(r_cool["clip_spec"]),
        float(r_cool["comb_f1"]),
    ]
    colors = [PURPLE, BLUE, "#3575b8", "#c84b1a", RED]
    y = np.arange(len(labels))[::-1]
    ax.axvline(90.0, ymin=0.0, ymax=0.94, color=TEAL, lw=1.8, ls="--", zorder=2)
    ax.text(
        90.0, 4.62, "90% gate", ha="center", va="bottom",
        fontsize=pt(13.5), color=TEAL, fontweight="bold",
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.2}, zorder=5,
    )
    bars = ax.barh(y, values, height=0.58, color=colors, edgecolor="none", zorder=3)
    for bar, val in zip(bars, values):
        cy = bar.get_y() + bar.get_height() / 2
        inside = val >= 68.0
        tx = val - 2.2 if inside else val + 1.8
        ha = "right" if inside else "left"
        tc = "white" if inside else INK
        ax.text(tx, cy, f"{val:.1f}%", va="center", ha=ha, fontsize=pt(15), color=tc, fontweight="bold", zorder=4)
    # end for
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=pt(13.5))
    ax.set_xlim(0, 108)
    ax.set_ylim(-0.55, 4.75)
    ax.set_xticks([0, 25, 50, 75, 90, 100])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "90%", "100%"], fontsize=pt(12.5))
    ax.grid(True, axis="x", color=GRID, lw=0.75, zorder=0)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)

    # Right summary card (with pad=0.012*1200=14.4 px, outer right edge is 760+274+14.4=1048.4 <= 1056)
    card = FancyBboxPatch(
        (760 / width, 1 - 458 / height), 274 / width, 248 / height,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor="#f8fafc", edgecolor="#d0d5dd", lw=1.4,
        transform=fig.transFigure, zorder=1,
    )
    fig.add_artist(card)
    write(780, 236, "Same Model, tau = 0.55", 19.0, fontweight="bold", color=INK)

    rows = (
        ("Pos-only F1", f"{float(r_cool['pos_f1']):.2f}%", "#1d5fa7", "PASS"),
        ("Normal clip Spec.", f"{float(r_cool['clip_spec']):.2f}%", "#b84315", "FAIL"),
        ("Normal FA / cam-hr", f"{float(r_cool['fa_hr']):.2f}", RED, f"{r_cool['fp_clips']}/100 clips"),
    )
    for idx, (lbl, val, col, tag) in enumerate(rows):
        ry = 294 + idx * 58
        write(780, ry - 9, lbl, 14.5, color="#344054")
        write(1014, ry - 9, val, 18.5, ha="right", fontweight="bold", color=col)
        write(1014, ry + 14, tag, 12.5, ha="right", fontweight="bold", color=col)
        if idx < 2:
            fig.add_artist(
                Rectangle(
                    (780 / width, 1 - (ry + 28) / height), 234 / width, 1.2 / height,
                    color="#e4e7ec", lw=0, transform=fig.transFigure, zorder=2,
                )
            )
        # end if
    # end for

    write(
        154, 526,
        "Synthetic rail-CCTV corpus: 40 positive + 100 normal 120 s clips  ·  seed 20261223  ·  ISO/IEC TS 4213",
        16.0, color=MUTED,
    )
    return fig
# end def


def draw_tradeoff(pos_clips: list[tuple[float, list[float]]], neg_clips: list[list[float]]) -> plt.Figure:
    taus = [round(0.25 + 0.025 * i, 3) for i in range(25)]  # 0.250 .. 0.850
    pos_cool, pos_cap, clip_sp, win_sp, comb_f1 = [], [], [], [], []
    for tau in taus:
        rc = evaluate_threshold(pos_clips, neg_clips, tau, first_only=False)
        rk = evaluate_threshold(pos_clips, neg_clips, tau, first_only=True)
        pos_cool.append(float(rc["pos_f1"]))
        pos_cap.append(float(rk["pos_f1"]))
        clip_sp.append(float(rc["clip_spec"]))
        win_sp.append(float(rc["win_spec"]))
        comb_f1.append(float(rc["comb_f1"]))
    # end for

    fig = plt.figure(figsize=(10.0, 5.667), dpi=120)  # 1200x680 exact

    # Left panel: threshold sweep
    ax1 = fig.add_axes((0.075, 0.225, 0.48, 0.625))
    ax1.axvspan(0.55, 0.58, color="#fde8e0", alpha=0.80, zorder=0, label="F1-only trap (Spec < 90%)")
    ax1.axvspan(0.60, 0.70, color="#dff2ec", alpha=0.80, zorder=0, label="Dual-pass band (F1 & Spec >= 90%)")
    ax1.axhline(90.0, color="#344054", lw=1.2, ls="--", zorder=1)
    ax1.text(0.252, 91.2, "90% gate", fontsize=8.0, color="#344054", fontweight="bold", va="bottom")

    ax1.plot(taus, pos_cap, color=PURPLE, lw=1.9, ls=":", label="Pos-only F1 (first_only cap)", zorder=3)
    ax1.plot(taus, pos_cool, color=BLUE, lw=2.3, label="Pos-only F1 (cooldown 15 s)", zorder=4)
    ax1.plot(taus, win_sp, color="#4d90d6", lw=1.9, ls="-.", label="Window Spec. (10 s unit)", zorder=3)
    ax1.plot(taus, clip_sp, color=ORANGE, lw=2.3, label="Clip Spec. (120 s unit)", zorder=4)
    ax1.plot(taus, comb_f1, color=RED, lw=1.7, ls="--", label="Pooled F1 (incl. normal FPs)", zorder=3)

    # Mark key operating points at tau=0.55 and tau=0.65 in open whitespace
    r55 = evaluate_threshold(pos_clips, neg_clips, 0.55, first_only=False)
    r65 = evaluate_threshold(pos_clips, neg_clips, 0.65, first_only=False)
    ax1.scatter([0.55, 0.55], [float(r55["pos_f1"]), float(r55["clip_spec"])], s=44, color=[BLUE, ORANGE], zorder=5, edgecolor="white", lw=0.9)
    ax1.annotate(
        f"tau=0.55\nF1 {float(r55['pos_f1']):.1f}%\nSp {float(r55['clip_spec']):.1f}%",
        xy=(0.55, float(r55["clip_spec"])), xytext=(0.455, 31.0),
        fontsize=7.3, color="#344054", fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 1.1},
        bbox={"boxstyle": "round,pad=0.28", "facecolor": "white", "edgecolor": "#d0d5dd", "lw": 0.9},
        zorder=6,
    )
    ax1.scatter([0.65, 0.65], [float(r65["pos_f1"]), float(r65["clip_spec"])], s=44, color=[BLUE, TEAL], zorder=5, edgecolor="white", lw=0.9)
    ax1.annotate(
        f"tau=0.65\nF1 {float(r65['pos_f1']):.1f}%\nSp {float(r65['clip_spec']):.1f}%",
        xy=(0.65, float(r65["clip_spec"])), xytext=(0.735, 92.0),
        fontsize=7.0, color="#14532d", fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": TEAL, "lw": 1.1},
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#b7e4c7", "lw": 0.9},
        va="center", zorder=6,
    )

    ax1.set_xlim(0.24, 0.87)
    ax1.set_ylim(20, 105)
    ax1.set_xlabel("Alarm score threshold (tau)", fontsize=9.8)
    ax1.set_ylabel("Score (%)", fontsize=9.8)
    ax1.set_title("A. Threshold Sweep on Synthetic Rail CCTV", fontsize=10.8, fontweight="bold", pad=10)
    ax1.grid(True, color=GRID, lw=0.7, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.48, -0.35), ncol=2, fontsize=7.4, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    # Right panel: counting-unit illusion Spec_clip = (1 - p)^K
    ax2 = fig.add_axes((0.635, 0.225, 0.335, 0.625))
    per_win_fa_pct = np.linspace(0.0, 5.0, 200)  # 0% .. 5% per 10 s window
    p = per_win_fa_pct / 100.0
    durations = (
        (30, "30 s clip (K = 3)", "#4d90d6"),
        (120, "120 s clip (K = 12)", BLUE),
        (300, "300 s clip (K = 30)", ORANGE),
        (600, "600 s clip (K = 60)", RED),
    )
    ax2.axhline(90.0, color="#344054", lw=1.2, ls="--", zorder=1)
    for secs, label, col in durations:
        k = secs // WIN_LEN_S
        spec_clip = 100.0 * np.power(1.0 - p, k)
        ax2.plot(per_win_fa_pct, spec_clip, color=col, lw=2.2, label=label, zorder=3)
    # end for

    # Vertical reference at p = 1.0% per 10 s window (99% window Specificity)
    ax2.axvline(1.0, color=MUTED, lw=1.0, ls=":", zorder=2)
    ax2.scatter([1.0, 1.0], [100 * (0.99 ** 12), 100 * (0.99 ** 60)], s=38, color=[BLUE, RED], zorder=5, edgecolor="white", lw=0.8)
    ax2.annotate(
        f"{100 * (0.99 ** 12):.1f}%",
        xy=(1.0, 100 * (0.99 ** 12)), xytext=(1.22, 77.5),
        fontsize=7.7, color=BLUE, fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": BLUE, "lw": 0.9},
        bbox={"boxstyle": "round,pad=0.14", "facecolor": "white", "edgecolor": "none"},
        zorder=6,
    )
    ax2.annotate(
        f"{100 * (0.99 ** 60):.1f}%",
        xy=(1.0, 100 * (0.99 ** 60)), xytext=(1.26, 56.5),
        fontsize=7.7, color=RED, fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": RED, "lw": 0.9},
        bbox={"boxstyle": "round,pad=0.14", "facecolor": "white", "edgecolor": "none"},
        zorder=6,
    )
    ax2.text(1.08, 13.0, "p = 1%\n(99% win Sp)", fontsize=7.3, color=MUTED, va="center",
             bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#e4e7ec", "lw": 0.8})

    ax2.set_xlim(0.0, 5.0)
    ax2.set_ylim(0, 105)
    ax2.set_xlabel("False-alarm prob. per 10 s window (%)", fontsize=9.5)
    ax2.set_ylabel("Whole-clip Specificity (%)", fontsize=9.5)
    ax2.set_title("B. Counting-Unit Illusion: (1 − p)^K", fontsize=10.8, fontweight="bold", pad=10)
    ax2.grid(True, color=GRID, lw=0.7, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.48, -0.35), ncol=1, fontsize=7.6, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    fig.suptitle(
        "Event-Only F1 Blind Spot & Specificity Counting-Unit Sensitivity (Synthetic Corpus, seed = 20261223)",
        fontsize=12.0, fontweight="bold", y=0.96,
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
    pos_clips, neg_clips = generate_corpus(SEED)
    save_webp(draw_cover(pos_clips, neg_clips), "cover.webp")
    save_webp(draw_tradeoff(pos_clips, neg_clips), "f1-specificity-tradeoff.webp")
# end def


if __name__ == "__main__":
    main()
# end if
