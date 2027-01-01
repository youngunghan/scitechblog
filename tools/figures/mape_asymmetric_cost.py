#!/usr/bin/env python3
"""Generate deterministic synthetic audit metrics and two WebP figures for
Railroad Science #3: MAPE vs. Asymmetric Rail Inventory Cost.

Run from the repository root:

    python3 tools/figures/mape_asymmetric_cost.py

Output: cover.webp and accuracy-cost-inversion.webp in
assets/img/posts/mape-vs-asymmetric-inventory-cost/
Needs NumPy, SciPy, Matplotlib, and Pillow (drawn with Python 3.13.9,
NumPy 2.3.5, SciPy 1.16.3, Matplotlib 3.10.6, and Pillow 12.0.0).

All demand series, distributions, and regression covariates are 100% synthetic
(seed = 20270101): zero proprietary datasets or external dependencies.
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch
from PIL import Image
from scipy.optimize import linprog
from scipy.sparse import csc_matrix, eye, hstack
from scipy.stats import nbinom, norm

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/mape-vs-asymmetric-inventory-cost"

SEED = 20270101

BLUE = "#1d5fa7"
ORANGE = "#c84b1a"
TEAL = "#1f8a70"
PURPLE = "#6f42c1"
RED = "#b91c1c"
SLATE = "#475569"
MUTED = "#525e6f"
INK = "#222222"
GRID = "#e4e4e4"


def exact_nv_cost_lognormal(q: float, mu: float, sig: float, cu: float, co: float) -> float:
    """Exact expected Newsvendor cost E[cu*(Y-q)_+ + co*(q-Y)_+] for LogNormal(mu, sig^2)."""
    m = math.exp(mu + 0.5 * sig ** 2)
    z = (math.log(q) - mu) / sig
    p_le = float(norm.cdf(z))
    ey_le = m * float(norm.cdf(z - sig))
    ey_gt = m - ey_le
    p_gt = 1.0 - p_le
    return cu * (ey_gt - q * p_gt) + co * (q * p_le - ey_le)
# end def


def fit_quantile_lp(x_mat: np.ndarray, y_vec: np.ndarray, tau: float) -> np.ndarray:
    """Exact pinball-loss quantile regression via HiGHS linear programming."""
    n, p = x_mat.shape
    c = np.concatenate([np.zeros(p), np.full(n, tau), np.full(n, 1.0 - tau)])
    a_eq = hstack([csc_matrix(x_mat), eye(n, format="csc"), -eye(n, format="csc")], format="csc")
    bounds = [(None, None)] * p + [(0.0, None)] * (2 * n)
    res = linprog(c, A_eq=a_eq, b_eq=y_vec, bounds=bounds, method="highs")
    if not res.success:
        raise RuntimeError(f"HiGHS LP failed: {res.message}")
    # end if
    return res.x[:p]
# end def


def compute_ch2_data() -> dict[str, tuple[float, float]]:
    mu = math.log(100.0)
    sig = 0.8
    cu, co = 9.0, 1.0
    alpha = cu / (cu + co)
    points = {
        "MAPE-opt": math.exp(mu - sig ** 2),
        "WAPE/Med": math.exp(mu),
        "RMSE/Mean": math.exp(mu + 0.5 * sig ** 2),
        "Q90 opt": math.exp(mu + sig * float(norm.ppf(alpha))),
    }
    return {k: (q, exact_nv_cost_lognormal(q, mu, sig, cu, co)) for k, q in points.items()}
# end def


def compute_ch3_summary() -> dict[str, float]:
    ks = np.arange(0, 200)
    pmf = np.zeros_like(ks, dtype=float)
    pmf[0] = 0.70
    pmf[1:] = 0.30 * nbinom.pmf(ks[1:] - 1, n=2, p=0.25)
    cu, co = 19.0, 1.0
    c_zero = float(np.sum(pmf * (cu * np.maximum(ks - 0.0, 0.0) + co * np.maximum(0.0 - ks, 0.0))))
    c_q95 = float(np.sum(pmf * (cu * np.maximum(ks - 11.0, 0.0) + co * np.maximum(11.0 - ks, 0.0))))
    return {"c_zero": c_zero, "c_q95": c_q95}
# end def


def compute_ch4_results() -> list[tuple[str, float, float, float, float]]:
    """Return (label, cost, mape_pct, csl_calm, csl_peak) on held-out test split."""
    rng = np.random.default_rng(SEED + 400)
    t_len = 1200
    t = np.arange(t_len)
    season_sin = np.sin(2.0 * np.pi * t / 52.0)
    season_cos = np.cos(2.0 * np.pi * t / 52.0)
    peak = (season_cos > 0.35).astype(float)
    load = np.clip(0.5 + 0.25 * season_cos + rng.normal(0.0, 0.15, size=t_len), 0.05, 1.2)
    x_all = np.column_stack([np.ones(t_len), load, peak, season_sin, season_cos])
    mu_true = 3.8 + 0.9 * load + 0.35 * peak + 0.25 * season_sin
    sig_true = 0.25 + 0.65 * peak + 0.15 * load
    y_all = np.exp(mu_true + sig_true * rng.normal(size=t_len))

    x_tr, y_tr = x_all[:800], y_all[:800]
    x_te, y_te = x_all[800:], y_all[800:]
    peak_te = peak[800:]

    cu, co = 19.0, 1.0
    alpha = cu / (cu + co)

    beta_ols, *_ = np.linalg.lstsq(x_tr, y_tr, rcond=None)
    pred_ols = np.maximum(x_te @ beta_ols, 1.0)
    resid_tr = y_tr - x_tr @ beta_ols
    sd_hom = float(np.std(resid_tr, ddof=x_tr.shape[1]))
    pred_ols_norm = np.maximum(pred_ols + float(norm.ppf(alpha)) * sd_hom, 1.0)
    pred_ols_emp = np.maximum(pred_ols + float(np.quantile(resid_tr, alpha)), 1.0)
    pred_qr_y = np.maximum(x_te @ fit_quantile_lp(x_tr, y_tr, alpha), 1.0)
    pred_qr_log = np.exp(x_te @ fit_quantile_lp(x_tr, np.log(y_tr), alpha))
    pred_oracle = np.exp(mu_true[800:] + sig_true[800:] * float(norm.ppf(alpha)))

    out = []
    for label, pred in (
        ("OLS\n(RMSE-opt)", pred_ols),
        ("OLS + Homosc.\nNormal SS", pred_ols_norm),
        ("OLS + Homosc.\nEmp Q95", pred_ols_emp),
        ("Direct Linear\nQR (LP)", pred_qr_y),
        ("Log-Space\nQR (exp LP)", pred_qr_log),
        ("Oracle\nTrue Q95", pred_oracle),
    ):
        mape = float(np.mean(np.abs(y_te - pred) / y_te) * 100.0)
        cost = float(np.mean(cu * np.maximum(y_te - pred, 0.0) + co * np.maximum(pred - y_te, 0.0)))
        csl_calm = float(np.mean(y_te[peak_te == 0] <= pred[peak_te == 0]) * 100.0)
        csl_peak = float(np.mean(y_te[peak_te == 1] <= pred[peak_te == 1]) * 100.0)
        out.append((label, cost, mape, csl_calm, csl_peak))
    # end for
    return out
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


def draw_cover() -> plt.Figure:
    width, height, dpi = 1200, 630, 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)

    def pt(pixels: float) -> float:
        return pixels * 72 / dpi
    # end def

    def write(x: float, y: float, text: str, pixels: float, **kwargs) -> None:
        kwargs.setdefault("va", "center")
        fig.text(x / width, 1 - y / height, text, fontsize=pt(pixels), **kwargs)
    # end def

    # Keep all visual elements & WebP ringing strictly inside x=[144, 1056].
    write(160, 90, "Lower MAPE, 2.7x Higher Cost.", 38, fontweight="bold")
    write(160, 138, "Why forecast accuracy metrics fail asymmetric rail inventory  |  Railroad Science #3", 17.5, color=MUTED)

    ch2 = compute_ch2_data()
    ch3 = compute_ch3_summary()
    ch4 = compute_ch4_results()
    ols_cost = ch4[0][1]
    qr_log_cost = ch4[4][1]
    qr_drop_pct = (1.0 - qr_log_cost / ols_cost) * 100.0
    inv_ratio = ch2["MAPE-opt"][1] / ch2["Q90 opt"][1]
    int_ratio = ch3["c_zero"] / ch3["c_q95"]

    cards = (
        ("1", "MAPE = (-1)-median", "e^(mu - sigma^2) vs mean e^(mu + sigma^2/2)", "61.7% under-forecast at sigma = 0.8", BLUE, "#eef4fc"),
        ("2", "Accuracy-cost inversion", "MAPE-opt: 57.6% MAPE, 21.3% CSL", f"Cost {ch2['MAPE-opt'][1]:.1f} vs Q90 {ch2['Q90 opt'][1]:.1f} ({inv_ratio:.2f}x higher)", RED, "#fceeee"),
        ("3", "Intermittent q = 0 trap", "p_zero = 0.70 -> q = 0 wins WAPE & sMAPE", f"0% fill rate, {int_ratio:.2f}x cost vs Q95 (q=11)", ORANGE, "#fdf1ec"),
        ("4", "Heteroscedastic QR (LP)", "Homosc. Emp Q95: 100% calm / 88.8% peak", f"Log-Space QR cuts cost {qr_drop_pct:.1f}% vs OLS", TEAL, "#edf7f4"),
    )

    col_w = 414.0
    row_h = 122.0
    xs = (169.0, 169.0 + col_w + 34.0)
    ys = (196.0, 196.0 + row_h + 26.0)

    for idx, (num, title, line1, line2, accent, tint) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        cx = xs[col]
        cy = ys[row]
        card = FancyBboxPatch(
            (cx / width, 1 - (cy + row_h) / height), col_w / width, row_h / height,
            boxstyle="round,pad=0.008,rounding_size=0.015",
            facecolor=tint, edgecolor=accent, lw=1.6,
            transform=fig.transFigure, zorder=1,
        )
        fig.add_artist(card)
        badge = FancyBboxPatch(
            ((cx + 8) / width, 1 - (cy + 42) / height), 32 / width, 32 / height,
            boxstyle="round,pad=0.002,rounding_size=0.008",
            facecolor=accent, edgecolor="none",
            transform=fig.transFigure, zorder=2,
        )
        fig.add_artist(badge)
        write(cx + 24, cy + 26, num, 18, ha="center", fontweight="bold", color="white", zorder=3)
        write(cx + 52, cy + 25, title, 18.0, fontweight="bold", color=INK, zorder=3)
        write(cx + 10, cy + 66, line1, 13.6, color="#344054", zorder=3)
        write(cx + 10, cy + 98, line2, 14.0, fontweight="bold", color=accent, zorder=3)
    # end for

    write(
        600, 528,
        "100% synthetic rail-depot audit  ·  seed 20270101  ·  LogNormal + NegBin + HiGHS LP",
        13.8, ha="center", color="#166552", fontweight="bold",
    )
    return fig
# end def


def draw_inversion_chart() -> plt.Figure:
    mu = math.log(100.0)
    sig = 0.8
    cu, co = 9.0, 1.0
    ch2 = compute_ch2_data()
    ch4 = compute_ch4_results()

    fig = plt.figure(figsize=(10.0, 5.667), dpi=120)  # exact 1200x680

    # Panel A: Exact expected Newsvendor cost vs order quantity q
    ax1 = fig.add_axes((0.078, 0.175, 0.402, 0.675))
    qs = np.linspace(25.0, 420.0, 400)
    costs = np.array([exact_nv_cost_lognormal(float(q), mu, sig, cu, co) for q in qs])
    ax1.plot(qs, costs, color=SLATE, lw=2.3, zorder=2, label="Exact E[9(Y-q)+ + 1(q-Y)+]")

    marker_specs = (
        ("MAPE-opt", RED, "o", (84, 835)),
        ("WAPE/Med", ORANGE, "s", (136, 608)),
        ("RMSE/Mean", PURPLE, "^", (180, 472)),
        ("Q90 opt", TEAL, "D", (245, 222)),
    )
    for key, col, mk, (tx, ty) in marker_specs:
        qx, cy = ch2[key]
        ax1.scatter([qx], [cy], color=col, s=56, marker=mk, zorder=4, edgecolor="white", linewidth=0.9)
        ax1.annotate(
            f"{key}\nq={qx:.1f}, cost={cy:.1f}",
            xy=(qx, cy), xytext=(tx, ty),
            fontsize=7.3, color=col, fontweight="bold",
            arrowprops={"arrowstyle": "->", "color": col, "lw": 1.0},
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": col, "lw": 0.8},
            zorder=5,
        )
    # end for

    ax1.set_xlim(18, 430)
    ax1.set_ylim(180, 960)
    ax1.set_xlabel("Order quantity q (units)", fontsize=9.5)
    ax1.set_ylabel("Expected Newsvendor cost", fontsize=9.5)
    ax1.set_title("A. Expected Newsvendor Cost vs. Order Quantity", fontsize=10.3, fontweight="bold", pad=10)
    ax1.grid(True, color=GRID, lw=0.75, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.text(
        0.50, -0.175,
        "LogNormal(mu=ln 100, sigma=0.8), cu:co = 9:1 (alpha* = 0.90)",
        transform=ax1.transAxes, ha="center", va="top", fontsize=7.8, color=MUTED,
    )

    # Panel B: Held-out operational cost vs MAPE (Challenge 4, cu:co = 19:1, n = 400)
    ax2 = fig.add_axes((0.615, 0.175, 0.355, 0.675))
    labels = [r[0] for r in ch4]
    bar_costs = [r[1] for r in ch4]
    bar_mapes = [r[2] for r in ch4]
    bar_colors = [RED, ORANGE, PURPLE, BLUE, TEAL, "#0f766e"]

    y_pos = np.arange(len(labels))[::-1]
    bars = ax2.barh(y_pos, bar_costs, height=0.60, color=bar_colors, zorder=3)
    for bar, cst, mp, col in zip(bars, bar_costs, bar_mapes, bar_colors):
        cy = bar.get_y() + bar.get_height() / 2.0
        ax2.text(
            cst + 14.0, cy,
            f"{cst:.1f}\n(MAPE {mp:.1f}%)",
            ha="left", va="center", fontsize=6.9, color=col, fontweight="bold",
        )
    # end for

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, fontsize=7.7)
    ax2.set_xlim(0, 960)
    ax2.set_xlabel("Held-out mean operational cost (lower is better)", fontsize=9.2)
    ax2.set_title("B. Held-Out Cost vs. MAPE (cu:co = 19:1, n = 400)", fontsize=9.6, fontweight="bold", pad=10)
    ax2.grid(True, axis="x", color=GRID, lw=0.75, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.text(
        0.50, -0.175,
        "Strict temporal split (800 train / 400 test), heteroscedastic peak volatility",
        transform=ax2.transAxes, ha="center", va="top", fontsize=7.6, color=MUTED,
    )

    fig.suptitle(
        "Railroad Science #3: Why Lower MAPE Produces Higher Asymmetric Inventory Cost (seed = 20270101)",
        fontsize=11.4, fontweight="bold", y=0.955,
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
    save_webp(draw_cover(), "cover.webp")
    save_webp(draw_inversion_chart(), "accuracy-cost-inversion.webp")
# end def


if __name__ == "__main__":
    main()
# end if
