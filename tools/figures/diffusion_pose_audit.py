#!/usr/bin/env python3
"""Generate deterministic synthetic audit metrics and two WebP figures for the
score-based diffusion 3D binding-pose self-audit post.

Run from the repository root:

    python3 tools/figures/diffusion_pose_audit.py

Output: cover.webp and dsm-loss-and-rmsd-audit.webp in
assets/img/posts/score-based-diffusion-3d-pose-audit/
Needs NumPy, Matplotlib, and Pillow (drawn with Python 3.13.9,
NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0).

All ligand coordinates, noise draws, and score evaluations are 100% synthetic
(seed = 20260616): zero private datasets, code, or external dependencies.
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "assets/img/posts/score-based-diffusion-3d-pose-audit"

SEED = 20260616
POSITION_SCALE = 10.0

BLUE = "#1d5fa7"
ORANGE = "#c84b1a"
TEAL = "#1f8a70"
PURPLE = "#6f42c1"
RED = "#b91c1c"
MUTED = "#525e6f"
INK = "#222222"
GRID = "#e4e4e4"


def make_chiral_ligand(n_atoms: int = 24, target_std: float = 2.83) -> np.ndarray:
    """Create a centered chiral 3D ligand proxy (N, 3) in Angstroms."""
    if n_atoms < 4 or target_std <= 0.0:
        raise ValueError("n_atoms must be >= 4 and target_std must be > 0")
    # end if
    t = np.linspace(0.0, 2.7 * np.pi, n_atoms)
    x = 2.1 * np.cos(t) + 0.35 * np.sin(2.0 * t)
    y = 2.1 * np.sin(t) + 0.25 * np.cos(3.0 * t)
    z = 0.38 * np.arange(n_atoms) + 0.45 * np.sin(0.7 * t)
    pts = np.stack([x, y, z], axis=1)
    pts -= pts.mean(axis=0, keepdims=True)
    pts *= target_std / pts.std()
    return pts
# end def


def random_so3(rng: np.random.Generator) -> np.ndarray:
    """Draw a proper 3D rotation matrix R with det(R) = +1."""
    u, _, vt = np.linalg.svd(rng.normal(size=(3, 3)))
    r = u @ vt
    if np.linalg.det(r) < 0.0:
        u = u.copy()
        u[:, -1] *= -1.0
        r = u @ vt
    # end if
    return r
# end def


def kabsch_rmsd(pred: np.ndarray, target: np.ndarray, enforce_so3: bool = True) -> float:
    """Compute centered Kabsch per-atom RMSD (Angstroms) with optional SO(3) guard."""
    if pred.shape != target.shape or pred.ndim != 2 or pred.shape[1] != 3:
        raise ValueError(f"expected matching (N, 3) arrays, got {pred.shape} and {target.shape}")
    # end if
    pc = pred - pred.mean(axis=0, keepdims=True)
    qc = target - target.mean(axis=0, keepdims=True)
    u, _, vt = np.linalg.svd(pc.T @ qc)
    r = u @ vt
    if enforce_so3 and np.linalg.det(r) < 0.0:
        u = u.copy()
        u[:, -1] *= -1.0
        r = u @ vt
    # end if
    aligned = pc @ r
    return float(np.sqrt(np.mean(np.sum((aligned - qc) ** 2, axis=1))))
# end def


def unaligned_per_atom_rmsd(pred: np.ndarray, target: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum((pred - target) ** 2, axis=1))))
# end def


def unaligned_3n_rmsd(pred: np.ndarray, target: np.ndarray) -> float:
    return float(np.sqrt(np.mean((pred - target) ** 2)))
# end def


def bond_mae(pred: np.ndarray, ref: np.ndarray) -> float:
    d_p = np.linalg.norm(np.diff(pred, axis=0), axis=1)
    d_r = np.linalg.norm(np.diff(ref, axis=0), axis=1)
    return float(np.mean(np.abs(d_p - d_r)))
# end def


def huber(diff: np.ndarray, delta: float = 1.0) -> np.ndarray:
    a = np.abs(diff)
    return np.where(a < delta, 0.5 * a ** 2, delta * (a - 0.5 * delta))
# end def


def compute_dsm_scaling(seed: int = SEED) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    sigmas = np.geomspace(0.1, 10.0, 9)
    eps = rng.normal(size=(len(sigmas), 20000))
    unwt_l2, unwt_huber, sigma2_l2, sat_pct = [], [], [], []
    for i, s in enumerate(sigmas):
        target = -eps[i] / s
        unwt_l2.append(float(np.mean(target ** 2)))
        unwt_huber.append(float(np.mean(huber(target, 1.0))))
        sigma2_l2.append(float(np.mean((s ** 2) * (target ** 2))))
        sat_pct.append(float(np.mean(np.abs(target) > 1.0) * 100.0))
    # end for
    return sigmas, np.array(unwt_l2), np.array(unwt_huber), np.array(sigma2_l2), np.array(sat_pct)
# end def


def compute_rmsd_cases(seed: int = SEED) -> dict[str, tuple[float, float, float, float]]:
    rng = np.random.default_rng(seed)
    _ = rng.normal(size=(9, 20000))  # advance identically to Challenge 1
    lig = make_chiral_ligand(24, 2.83)
    r_true = random_so3(rng)
    lig_rt = lig @ r_true + np.array([3.5, -2.0, 4.0])
    lig_mirror = lig.copy()
    lig_mirror[:, 2] *= -1.0
    noise_matched = rng.normal(0.0, lig.std(), size=lig.shape)
    noise_matched -= noise_matched.mean(axis=0, keepdims=True)
    noise_matched *= lig.std() / noise_matched.std()

    # Single representative draw from exact per-atom marginal p(x_i) = Uniform(S^2_{r_i})
    ref_rad = np.linalg.norm(lig, axis=1, keepdims=True)
    z = rng.normal(size=lig.shape)
    fact_sample = z / np.linalg.norm(z, axis=1, keepdims=True) * ref_rad

    cases = {}
    for label, pred in (
        ("Rigid rot+shift", lig_rt),
        ("Chiral mirror", lig_mirror),
        ("Var-matched\nnoise", noise_matched),
        ("Factorized\noracle", fact_sample),
    ):
        cases[label] = (
            unaligned_3n_rmsd(pred, lig),
            kabsch_rmsd(pred, lig, enforce_so3=False),
            kabsch_rmsd(pred, lig, enforce_so3=True),
            bond_mae(pred, lig),
        )
    # end for
    return cases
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

    # Keep all visual elements & WebP ringing safely inside x=[144, 1056].
    # Outer box edge = 168 - 9.6 = 158.4 left, 1032 + 9.6 = 1041.6 right (14 px spare).
    write(160, 90, "Loss Dropped 48,000x.", 42, fontweight="bold")
    write(160, 138, "The 3D poses still failed  |  score-based diffusion self-audit", 19.5, color=MUTED)

    cards = (
        ("1", "Unweighted Huber DSM", "91.9% linear-saturated at sigma = 0.1", "Loss scale spans 1,493:1 (L2: 9,924:1)", BLUE, "#eef4fc"),
        ("2", "Unaligned / O(3) RMSD", "3N avg shrinks by 1/sqrt(3); O(3) flips", "Chiral mirror: 0.00 A vs 4.51 A SO(3)", PURPLE, "#f4effb"),
        ("3", "Bad Langevin schedule", "100x1 at c=0.01 blows up to 34.6 A", "10x10 at c=0.08 -> 1.22 A (same NFE)", ORANGE, "#fdf1ec"),
        ("4", "Per-atom MLP ceiling", "No message passing across atoms", "0.00 A radial err, 4.82 A bond MAE", RED, "#fceeee"),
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
        write(cx + 52, cy + 25, title, 18.2, fontweight="bold", color=INK, zorder=3)
        write(cx + 10, cy + 66, line1, 13.8, color="#344054", zorder=3)
        write(cx + 10, cy + 98, line2, 14.2, fontweight="bold", color=accent, zorder=3)
    # end for

    write(
        600, 528,
        "100% synthetic 24-atom chiral ligand  ·  seed 20260616  ·  Kabsch SO(3) + exact DSM + Langevin",
        13.8, ha="center", color="#166552", fontweight="bold",
    )
    return fig
# end def


def draw_audit_chart() -> plt.Figure:
    sigmas, unwt_l2, unwt_huber, sigma2_l2, sat_pct = compute_dsm_scaling(SEED)
    cases = compute_rmsd_cases(SEED)

    fig = plt.figure(figsize=(10.0, 5.667), dpi=120)  # exact 1200x680

    # Panel A: log-log DSM scaling across sigma in [0.1, 10.0]
    ax1 = fig.add_axes((0.080, 0.235, 0.425, 0.605))
    l2_span = unwt_l2[0] / unwt_l2[-1]
    hub_span = unwt_huber[0] / unwt_huber[-1]
    ax1.loglog(sigmas, unwt_l2, color=RED, lw=2.3, marker="o", ms=4.5, label=f"Unweighted L2 ({l2_span:,.0f}:1 span)", zorder=3)
    ax1.loglog(sigmas, unwt_huber, color=ORANGE, lw=2.3, marker="s", ms=4.5, label=f"Unweighted Huber, d=1 ({hub_span:,.0f}:1 span)", zorder=4)
    ax1.loglog(sigmas, sigma2_l2, color=TEAL, lw=2.3, marker="^", ms=5.0, label="Canonical sigma^2 * L2 (flat ~1.0)", zorder=5)

    ax1.annotate(
        f"sigma=0.1\n{sat_pct[0]:.1f}% saturated",
        xy=(sigmas[0], unwt_huber[0]), xytext=(0.11, 0.16),
        fontsize=7.3, color=ORANGE, fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 1.0},
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#fed7aa", "lw": 0.9},
        zorder=6,
    )
    ax1.annotate(
        "99.1 vs 0.01",
        xy=(sigmas[0], unwt_l2[0]), xytext=(0.22, 72.0),
        fontsize=7.3, color=RED, fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": RED, "lw": 1.0},
        bbox={"boxstyle": "round,pad=0.20", "facecolor": "white", "edgecolor": "#fecaca", "lw": 0.9},
        zorder=6,
    )

    ax1.set_xlim(0.08, 12.5)
    ax1.set_ylim(0.002, 220.0)
    ax1.set_xlabel("Noise level sigma (log scale)", fontsize=9.5)
    ax1.set_ylabel("Mean per-coord loss (log scale)", fontsize=9.5)
    ax1.set_title("A. Zero-Score DSM Loss Weighting", fontsize=10.7, fontweight="bold", pad=10)
    ax1.grid(True, which="major", color=GRID, lw=0.75, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.48, -0.35), ncol=1, fontsize=7.6, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    # Panel B: RMSD metric comparison across 4 synthetic geometry checks
    ax2 = fig.add_axes((0.575, 0.235, 0.395, 0.605))
    labels = list(cases.keys())
    x = np.arange(len(labels))
    w = 0.26
    vals_3n = [cases[k][0] for k in labels]
    vals_o3 = [cases[k][1] for k in labels]
    vals_so3 = [cases[k][2] for k in labels]

    b1 = ax2.bar(x - w, vals_3n, width=w, color="#64748b", label="Unaligned 3N (1/sqrt(3) bias)", zorder=3)
    b2 = ax2.bar(x, vals_o3, width=w, color=PURPLE, label="Unguarded O(3) SVD", zorder=3)
    b3 = ax2.bar(x + w, vals_so3, width=w, color=BLUE, label="Proper SO(3) Kabsch", zorder=3)

    for bars, col in ((b1, "#475569"), (b2, PURPLE), (b3, BLUE)):
        for bar in bars:
            h = bar.get_height()
            cx = bar.get_x() + bar.get_width() / 2.0
            ax2.text(cx, h + 0.16, f"{h:.2f}", ha="center", va="bottom", fontsize=6.7, color=col, fontweight="bold")
        # end for
    # end for

    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.0)
    ax2.set_ylim(0, 8.8)
    ax2.set_ylabel("RMSD (Angstroms)", fontsize=9.5)
    ax2.set_title("B. What Each RMSD Definition Reports", fontsize=10.7, fontweight="bold", pad=10)
    ax2.grid(True, axis="y", color=GRID, lw=0.75, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.48, -0.35), ncol=1, fontsize=7.6, frameon=True, facecolor="white", edgecolor="#e4e7ec")

    fig.suptitle(
        "Score-Based Diffusion 3D Pose Self-Audit: Loss Weighting & RMSD Definitions (seed = 20260616)",
        fontsize=11.8, fontweight="bold", y=0.955,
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
    save_webp(draw_audit_chart(), "dsm-loss-and-rmsd-audit.webp")
# end def


if __name__ == "__main__":
    main()
# end if
