---
title: "Your Score-Matching Loss Dropped 48,000x. Here Is Why the 3D Poses Still Failed."
date: 2026-06-16 21:00:00 +0900
categories: [AI, Generative Models]
tags: [diffusion-models, generative-models, model-evaluation, negative-results, reproducibility, bioinformatics]
description: "Auditing a score-based diffusion prototype for 3D ligand binding poses revealed why a 48,000x loss drop and matched coordinate std hid broken geometry: unweighted Huber DSM loss, unaligned 3N RMSD (1/sqrt(3) bias), missing SO(3) chiral guards, bad Langevin mixing schedules, and a per-atom MLP structural ceiling."
author: seoultech
image:
  path: assets/img/posts/score-based-diffusion-3d-pose-audit/cover.webp
  alt: "Four cards summarizing the score-based diffusion 3D pose self-audit: unweighted Huber DSM (1,493:1 span, 91.9% saturated at sigma=0.1), unaligned/O(3) RMSD (chiral mirror 0.00 A vs 4.51 A SO(3)), bad Langevin schedule (34.6 A vs 1.22 A at 100 NFE), and per-atom MLP ceiling (0.00 A radial err, 4.82 A bond MAE)"
math: true
mermaid: true
cite: true
---

## Introduction

A personal 3D ligand binding-pose prototype built with **denoising score matching (DSM)** and **annealed Langevin dynamics** looked healthy at first glance: training loss fell roughly **48,000×** (from about `37,000` to `0.76`), and generated coordinates roughly matched the global `mean` and `std` of the reference poses.

A line-by-line audit against [Vincent (2011)](https://www.iro.umontreal.ca/~vincentp/Publications/smdae_techreport.pdf), [Song & Ermon (2019)](https://arxiv.org/abs/1907.05600), and [Kabsch (1976)](https://doi.org/10.1107/S0567739476001873) showed that **neither headline number measured binding-pose accuracy**. The core DSM target $-\varepsilon / \sigma$ and Langevin discretization $x + s \cdot \nabla \log p + \sqrt{2s}\,z$ were actually right — the failures came from four surrounding choices:

1. **Unweighted Huber DSM loss** without the $\lambda(\sigma) = \sigma^2$ scaling factor (`91.9%` of coordinates saturated at $\sigma = 0.1$).
2. **Unaligned `3N` RMSD** (shrinking errors by $1/\sqrt{3}$), missing **$SO(3)$ chirality guards**, and a split `POSITION_SCALE = 10` factor causing a `10×` stats mismatch.
3. **Langevin schedule & initialization** (`min_sigma = 0.1`, `100 × 1` steps, `c = 0.01`) plus **in-sample evaluation** on training indices.
4. **A per-atom independent MLP** with no message passing across atoms and no $SE(3)$ equivariance.

> **Setup.** Because the original prototype lives in a private repository with a restricted dataset, every experiment below uses a **100% synthetic, deterministic 24-atom chiral 3D ligand** centered to `std = 2.83 Å` (mean sequential bond length `1.363 Å`), `POSITION_SCALE = 10.0`, NumPy 2.3.5, Python 3.13.9, `seed = 20260616`. Figures rendered with Matplotlib 3.10.6 and Pillow 12.0.0 (`tools/figures/diffusion_pose_audit.py`). Complete runnable script in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: Why Unweighted Huber DSM Loss Misrepresents Convergence

Under Gaussian perturbation $\tilde{x} = x + \sigma \varepsilon$ ($\varepsilon \sim \mathcal{N}(0, I)$), the exact DSM score target is:

$$
\nabla_{\tilde{x}} \log q_\sigma(\tilde{x} \mid x) = -\frac{\tilde{x} - x}{\sigma^2} = -\frac{\varepsilon}{\sigma}.
$$

Because $\|\nabla \log q_\sigma\| \propto 1/\sigma$, canonical Noise Conditional Score Networks ([Song & Ermon, 2019](https://arxiv.org/abs/1907.05600)) weight each noise level by $\lambda(\sigma) = \sigma^2$ so every level contributes $O(1)$ to the objective.

```mermaid
flowchart LR
    X["x̃ = x + σ·ε"] --> T["DSM target: -ε/σ (exact)"]
    T --> U1["Unweighted L2 → 1/σ² (9,924:1 span)"]
    T --> U2["Unweighted Huber (δ=1) → 91.9% saturated at σ=0.1"]
    T --> OK["Canonical σ²·L2 → flat ~1.00 across σ ∈ [0.1, 10]"]
```

In our synthetic Monte Carlo sweep (`20,000` draws per level, zero-score predictor $s \equiv 0$, $\sigma \in [0.1, 10.0]$):

| $\sigma$ | Unweighted L2 | Unweighted Huber ($\delta = 1$) | Huber linear-saturated (%) | Canonical $\sigma^2 \cdot \text{L2}$ |
|---:|---:|---:|---:|---:|
| **`0.100`** | **`99.1238`** | **`7.4570`** | **`91.9%`** | `0.9912` |
| `0.178` | `31.2166` | `3.9922` | `86.0%` | `0.9872` |
| `0.316` | `10.0215` | `2.0608` | `75.2%` | `1.0021` |
| `0.562` | `3.1906` | `0.9956` | `57.1%` | `1.0090` |
| `1.000` | `1.0061` | `0.4272` | `31.9%` | `1.0061` |
| `1.778` | `0.3193` | `0.1563` | `7.7%` | `1.0097` |
| `3.162` | `0.1020` | `0.0510` | `0.1%` | `1.0198` |
| `5.623` | `0.0321` | `0.0160` | `0.0%` | `1.0137` |
| **`10.000`** | **`0.0100`** | **`0.0050`** | **`0.0%`** | `0.9988` |

Unweighted L2 spans **`9,924:1`** across $\sigma \in [0.1, 10.0]$, letting the tiniest noise levels dominate gradients. Swapping L2 for Huber ($\delta = 1$) compresses that span to **`1,493:1`**, but forces **`91.9%`** of coordinates at $\sigma = 0.1$ into the linear tail — changing the Bayes-optimal target from the conditional mean (score) toward a median-like quantity and making a raw loss near `0.76` uncalibrated and non-comparable. (Separately, the prototype's headline "`37,000 → 0.76` = 1,000× drop" was actually closer to **48,684×**, a documentation arithmetic slip.)

![Two-panel figure comparing zero-score DSM loss weighting across sigma from 0.1 to 10.0 on log-log axes in Panel A, and RMSD values from unaligned 3N, unguarded O(3) SVD, and proper SO(3) Kabsch across four synthetic 3D geometries in Panel B](/assets/img/posts/score-based-diffusion-3d-pose-audit/dsm-loss-and-rmsd-audit.webp)
_Panel A: Zero-score DSM loss across $\sigma \in [0.1, 10.0]$ (`20,000` draws/level). Unweighted L2 spans `9,924:1`, Huber ($\delta = 1$) saturates `91.9%` of coordinates at $\sigma = 0.1$ (`1,493:1`), while canonical $\sigma^2 \cdot \text{L2}$ stays flat near `1.00`. Panel B: Three RMSD definitions evaluated on the same four synthetic 24-atom geometries (`seed = 20260616`)._

**Lesson:** Always weight DSM losses by $\lambda(\sigma) = \sigma^2$ (or parameterize $s_\theta = f_\theta / \sigma$ as in [Song & Ermon, 2020](https://arxiv.org/abs/2006.09011)) and log loss *per noise level* rather than as a single uncalibrated scalar.

## Challenge 2: Unaligned `3N` RMSD, Missing Chiral Guards, and Split Coordinate Scaling

The prototype originally evaluated poses with `sqrt(mean((pred - target) ** 2))`, which has **two** separate mathematical bugs:

1. **No rigid alignment:** A pose rotated and shifted in 3D space scored `10.160 Å` per-atom RMSD against itself (`0.0000 Å` after alignment).
2. **`3N` denominator instead of `N` atoms:** Dividing by $3N$ scalars instead of $N$ atoms shrinks every RMSD by an exact factor of $1/\sqrt{3} \approx 0.57735$:

$$
\text{RMSD}_{3N} = \sqrt{\frac{1}{3N}\sum_{i=1}^N \|p_i - q_i\|_2^2} = \frac{1}{\sqrt{3}}\,\text{RMSD}_{\text{atom}}.
$$

Proper [Kabsch alignment](https://doi.org/10.1107/S0567739476001873) centers both clouds, computes SVD $H = P_c^\top Q_c = U \Sigma V^\top$, and enforces a **proper rotation** $R \in SO(3)$ ($\det(R) = +1$) by flipping the sign of the last column of $U$ whenever $\det(U V^\top) < 0$. Skipping that determinant check lets $O(3)$ reflections falsely report **`0.0000 Å`** on a **chiral mirror enantiomer** — a chemically opposite molecule!

| Test geometry vs. 24-atom chiral ligand | Unaligned atom (Å) | Unaligned `3N` (Å) | Ratio (`atom / 3N`) | Unguarded $O(3)$ (Å) | Proper $SO(3)$ Kabsch (Å) | Bond MAE (Å) |
|---|---:|---:|---:|---:|---:|---:|
| Rigid rotation + shift `[3.5, -2.0, 4.0]` Å | `10.160` | `5.866` | **`1.73205`** ($\sqrt{3}$) | `0.0000` | **`0.0000`** | `0.000` |
| **Chiral mirror** ($z \mapsto -z$) | `7.354` | `4.246` | **`1.73205`** ($\sqrt{3}$) | **`0.0000`** (wrong!) | **`4.5078`** | `0.000` |
| Variance-matched Gaussian noise (`std = 2.830 Å`) | `7.069` | `4.081` | **`1.73205`** ($\sqrt{3}$) | `5.3997` | **`5.3997`** | **`4.472`** |
| Factorized per-atom oracle *(single draw in Panel B)* | — | `4.157` | — | `5.5701` | **`5.5701`** | `4.870` |

And notice the coordinate-scale bug discovered alongside RMSD: training normalized poses by `POSITION_SCALE = 10.0` (`std = 0.283`), while inference only multiplied by `10` inside the RMSD line — leaving summary statistics and plots off by an **exact `10×`**. Sharing one constant `POSITION_SCALE = 10.0` and rescaling once before stats, plots, and RMSD closes that gap completely.

**Lesson:** Use $SO(3)$-guarded Kabsch per-atom RMSD, always test it on a rotated copy *and* a mirror enantiomer, and compare generated poses against a variance-matched noise baseline.

## Challenge 3: Sampler Initialization (`min_sigma`), Mixing Schedule, and In-Sample Leakage

The prototype initialized annealed Langevin at `x ~ N(0, min_sigma^2)` (`0.1`) instead of `max_sigma` (`10.0`), ran only **`1` Langevin step per noise level** (`100 × 1`), and used step coefficient `c = 0.01` ($\text{step} = c\,\sigma^2$).

Testing the **exact analytic score** of a 2-mode rigid-conformation Gaussian mixture (ligand + mirror enantiomer, normalized by `POSITION_SCALE = 10.0`, $\sigma \in [0.05, 10.0]$, 30 trials) exposed a **non-obvious surprise**:

| Sampler schedule | `init_sigma` | Levels × Steps | Step coeff. `c` | Total NFE | Mean $SO(3)$ RMSD (Å) | Mean Bond MAE (Å) |
|---|---:|:---:|---:|---:|---:|---:|
| Prototype (`min_sigma`, 1-step) | `0.1` | `100 × 1` | `0.01` | `100` | **`34.616 ± 3.488`** | `45.487` |
| **Change `init_sigma` alone** | **`10.0`** | `100 × 1` | `0.01` | `100` | **`84.369 ± 7.962`** *(worse!)* | `113.446` |
| Multi-step, `min_sigma` init | `0.1` | `10 × 10` | `0.08` | `100` | `1.215 ± 0.118` | `0.901` |
| **Multi-step, `max_sigma` init** | **`10.0`** | **`10 × 10`** | **`0.08`** | **`100`** | **`1.216 ± 0.117`** | **`0.903`** |
| Canonical extra mixing | `10.0` | `10 × 25` | `0.08` | `250` | **`0.862 ± 0.069`** | **`0.583`** |

Look at row 2: **fixing `init_sigma` from `0.1` to `10.0` alone made RMSD 2.4× worse** (`34.6 → 84.4 Å`)! At `c = 0.01` across `100` steps, each step contracts toward a mode by only `0.99`, leaving $(0.99)^{100} \approx 36.6\%$ of the `10.0` initial radius untouched. Switching to `10 × 10` with `c = 0.08` drops RMSD **28×** (`34.6 → 1.22 Å`) at the **exact same 100 NFE**, and at that step size the large initial Gaussian noise washes out `init_sigma` quickly (matching `0.1` and `10.0`).

Separately, the prototype evaluated qualitative samples and RMSD on indices `[0, 1, 2, 10, 50]` — all inside the training set, with **no held-out split**. Even a perfect sampler cannot report generalization from in-sample indices.

**Lesson:** Don't tune `init_sigma` in isolation — verify contraction & inner-loop mixing on an exact analytic score *before* blaming the neural network, and always hold out an evaluation split.

## Challenge 4: The Structural Ceiling — Why a Per-Atom Independent MLP Breaks Molecular Bonds

Even if Challenges 1–3 are completely fixed, the prototype's score network processed every atom row **independently** (no pairwise distances, no edges, no message passing, no $SE(3)$ equivariance).

To measure that **architectural ceiling** without training bias, consider an **oracle per-atom factorized sampler**: under a uniformly distributed rigid rotation $R \sim \text{Uniform}(SO(3))$ around the origin, each atom $i \in \{1, \dots, 24\}$ has the **exact** single-atom marginal $p(x_i) = \text{Uniform}(S^2_{r_i})$ on the sphere of radius $r_i = \|x_i\|_2$. We sample each atom directly and independently from that exact marginal via $x_i = r_i z_i / \|z_i\|_2$ ($z_i \sim \mathcal{N}(0, I_3)$). Across 30 draws:

- **Per-atom radial error from origin:** **`0.0000 Å`** (every single marginal is exact).
- **$SO(3)$ Kabsch RMSD:** **`5.876 ± 0.348 Å`** *(worse than isotropic noise `5.400 Å`!)*.
- **Sequential bond-length MAE:** **`4.819 Å`** *(3.5× larger than the ligand's `1.363 Å` mean bond length)*.

No amount of training data, Huber tuning, or Langevin NFE can repair a model that cannot condition atom $i$'s score on atom $j$'s position. Solving 3D molecular generation requires $SE(3)$-equivariant message passing — such as [EGNN (Satorras et al., 2021)](https://arxiv.org/abs/2102.09844) or product-space torsion/translation/rotation diffusion as in [DiffDock (Corso et al., 2023)](https://arxiv.org/abs/2210.01776).

### Engineering Fixes Applied vs. Architectural Proposals

- **Applied (reproducibility & metric hygiene):** `SO(3)` Kabsch per-atom RMSD, single `POSITION_SCALE = 10.0` constant, deterministic `set_seed`, `pyproject.toml` / `requirements.txt`, aligned default `feature_dim = 56`, removed redundant `torch.tensor()` re-wrapping.
- **Proposed (not patched into legacy prototype):** $\sigma^2$-weighted L2 DSM loss, proper Langevin mixing schedule + `max_sigma` init, held-out train/test split, and replacing the per-atom MLP with an $SE(3)$-equivariant GNN.

## Results

| Audit check | Naive / Buggy value | Corrected / Reference value | Takeaway |
|---|---:|---:|---|
| Zero-score DSM loss ($\sigma \in [0.1, 10]$) | L2 `9,924:1`, Huber `1,493:1` (`91.9%` sat.) | $\sigma^2 \cdot \text{L2} \in [0.987, 1.020]$ | Unweighted loss mis-weights $\sigma$ |
| Rigid rot+shift RMSD | `unalign_3N = 5.866 Å` (`atom / 3N = √3`) | `SO(3) Kabsch = 0.0000 Å` | `3N` shrinks RMSD by `1/√3` |
| Chiral mirror ($z \mapsto -z$) | `O(3) SVD = 0.0000 Å` | **`SO(3) Kabsch = 4.5078 Å`** | Always check $\det(R) = +1$ |
| Coordinate scaling (`POSITION_SCALE = 10`) | `norm_std = 0.283` vs `2.830 Å` | Shared constant `× 10.0` once | Eliminates `10×` stats mismatch |
| Analytic 2-mode Langevin (`100 NFE`) | `100×1, c=0.01`: `34.616 Å` (`84.369 Å` w/ `init=10`) | **`10×10, c=0.08`: `1.216 Å`** (`0.862 Å` at `250 NFE`) | Mixing & step size dominate init |
| Factorized per-atom oracle (`30` draws) | Radial MAE `0.0000 Å` | **`SO(3) = 5.876 Å`, bond MAE `4.819 Å`** | Per-atom MLP cannot preserve bonds |

## What Didn't Work / Limitations

- **Synthetic proxy, not real docking benchmarks:** All numbers here come from a 24-atom synthetic chiral helix with an exact 2-mode score, not a protein-pocket docking dataset. Real binding-pose prediction adds receptor steric clashes, torsion-angle flexibility, and atom-type conditioning.
- **Engineering fixes alone don't unlock pose accuracy:** Fixing RMSD, seeding, and `POSITION_SCALE` makes evaluation honest, **not** accurate — the per-atom MLP ceiling remains until replaced by an $SE(3)$-equivariant graph model.
- **No claim about original author intent:** Whether unweighted Huber was chosen for gradient stability or by oversight is not inferred from code alone.

## Conclusion

1. **A plunging loss means nothing without a calibrated baseline.** Unweighted Huber across $\sigma \in [0.1, 10]$ saturates `91.9%` of coordinates at $\sigma = 0.1$ and spans `1,493:1`.
2. **Test your 3D metric on a rotation, a mirror, and Gaussian noise.** Unaligned `3N` RMSD hides a `1/√3` bias, and unguarded $O(3)$ SVD scores opposite enantiomers as `0.0000 Å`.
3. **Verify your sampler on an exact analytic score before blaming your network.** Changing `init_sigma` alone worsened RMSD from `34.6 Å` to `84.4 Å`, whereas fixing step contraction & mixing cut it `28×` at the same `100 NFE`.
4. **Check factorized ceilings early.** If an oracle with exact per-atom marginals breaks every bond (`4.82 Å` MAE), no hyperparameter sweep on a per-atom MLP can rescue the geometry.

## Reproduction

Save the script below as `diffusion_pose_audit_repro.py` and run `python3 diffusion_pose_audit_repro.py` (requires only `numpy`):

```python
"""Deterministic synthetic self-audit for score-based 3D pose diffusion."""

from __future__ import annotations

import numpy as np

SEED = 20260616


def make_chiral_ligand(n_atoms: int = 24, target_std: float = 2.83) -> np.ndarray:
    t = np.linspace(0.0, 2.7 * np.pi, n_atoms)
    x = 2.1 * np.cos(t) + 0.35 * np.sin(2.0 * t)
    y = 2.1 * np.sin(t) + 0.25 * np.cos(3.0 * t)
    z = 0.38 * np.arange(n_atoms) + 0.45 * np.sin(0.7 * t)
    pts = np.stack([x, y, z], axis=1)
    pts -= pts.mean(axis=0, keepdims=True)
    pts *= target_std / pts.std()
    return pts


def random_so3(rng: np.random.Generator) -> np.ndarray:
    u, _, vt = np.linalg.svd(rng.normal(size=(3, 3)))
    r = u @ vt
    if np.linalg.det(r) < 0.0:
        u = u.copy()
        u[:, -1] *= -1.0
        r = u @ vt
    return r


def kabsch_rmsd(pred: np.ndarray, target: np.ndarray, enforce_so3: bool = True) -> float:
    pc = pred - pred.mean(axis=0, keepdims=True)
    qc = target - target.mean(axis=0, keepdims=True)
    u, _, vt = np.linalg.svd(pc.T @ qc)
    r = u @ vt
    if enforce_so3 and np.linalg.det(r) < 0.0:
        u = u.copy()
        u[:, -1] *= -1.0
        r = u @ vt
    return float(np.sqrt(np.mean(np.sum((pc @ r - qc) ** 2, axis=1))))


def bond_mae(pred: np.ndarray, ref: np.ndarray) -> float:
    dp = np.linalg.norm(np.diff(pred, axis=0), axis=1)
    dr = np.linalg.norm(np.diff(ref, axis=0), axis=1)
    return float(np.mean(np.abs(dp - dr)))


def huber(diff: np.ndarray, delta: float = 1.0) -> np.ndarray:
    a = np.abs(diff)
    return np.where(a < delta, 0.5 * a ** 2, delta * (a - 0.5 * delta))


def main() -> None:
    rng = np.random.default_rng(SEED)
    sigmas = np.geomspace(0.1, 10.0, 9)
    eps = rng.normal(size=(len(sigmas), 20000))
    ul2, uh, sl2, sat = [], [], [], []
    for i, s in enumerate(sigmas):
        tgt = -eps[i] / s
        ul2.append(float(np.mean(tgt ** 2)))
        uh.append(float(np.mean(huber(tgt, 1.0))))
        sl2.append(float(np.mean((s ** 2) * (tgt ** 2))))
        sat.append(float(np.mean(np.abs(tgt) > 1.0) * 100.0))
    print(f"DSM_SPANS: unwt_L2={ul2[0]/ul2[-1]:.1f}x unwt_Huber={uh[0]/uh[-1]:.1f}x sat0={sat[0]:.1f}% s2_min={min(sl2):.4f} s2_max={max(sl2):.4f}")

    lig = make_chiral_ligand(24, 2.83)
    lig_rt = lig @ random_so3(rng) + np.array([3.5, -2.0, 4.0])
    lig_mirror = lig.copy()
    lig_mirror[:, 2] *= -1.0
    noise = rng.normal(0.0, lig.std(), size=lig.shape)
    noise -= noise.mean(axis=0, keepdims=True)
    noise *= lig.std() / noise.std()
    for name, pred in (("rigid_rot_shift", lig_rt), ("chiral_mirror", lig_mirror), ("var_matched_noise", noise)):
        ua = float(np.sqrt(np.mean(np.sum((pred - lig) ** 2, axis=1))))
        u3 = float(np.sqrt(np.mean((pred - lig) ** 2)))
        o3 = kabsch_rmsd(pred, lig, False)
        so3 = kabsch_rmsd(pred, lig, True)
        print(f"RMSD {name}: atom={ua:.3f} 3N={u3:.3f} ratio={ua/u3:.5f} O3={o3:.4f} SO3={so3:.4f} bond_MAE={bond_mae(pred, lig):.3f}")
    print(f"SCALE: orig_std={lig.std():.3f} norm_std={(lig/10.0).std():.3f} ref_bond={np.linalg.norm(np.diff(lig, axis=0), axis=1).mean():.3f}")

    modes = np.stack([lig / 10.0, lig_mirror / 10.0], axis=0)

    def exact_score(x: np.ndarray, sigma: float) -> np.ndarray:
        d2 = np.sum((x[None, ...] - modes) ** 2, axis=(1, 2))
        logits = -d2 / (2.0 * sigma ** 2)
        logits -= logits.max()
        w = np.exp(logits)
        w /= w.sum()
        return (np.tensordot(w, modes, axes=(0, 0)) - x) / (sigma ** 2)

    def run_lang(init_s: float, n_lvl: int, t_per: int, c: float, seed: int) -> tuple[float, float]:
        r = np.random.default_rng(seed)
        x = r.normal(0.0, init_s, size=modes[0].shape)
        for s in np.geomspace(10.0, 0.05, n_lvl):
            step = c * (s ** 2)
            for _ in range(t_per):
                sc = np.clip(exact_score(x, float(s)), -100.0, 100.0)
                x = np.clip(x + step * sc + np.sqrt(2.0 * step) * r.normal(size=x.shape), -50.0, 50.0)
        xa = x * 10.0
        return min(kabsch_rmsd(xa, lig), kabsch_rmsd(xa, lig_mirror)), bond_mae(xa, lig)

    for label, args in (
        ("proto_100x1_init0.1", (0.1, 100, 1, 0.01)),
        ("init_only_100x1_init10", (10.0, 100, 1, 0.01)),
        ("mix_10x10_init0.1_c0.08", (0.1, 10, 10, 0.08)),
        ("mix_10x10_init10_c0.08", (10.0, 10, 10, 0.08)),
        ("canon_10x25_init10_c0.08", (10.0, 10, 25, 0.08)),
    ):
        rs, bs = zip(*[run_lang(*args, SEED + 100 + k) for k in range(30)])
        print(f"LANG {label}: SO3={np.mean(rs):.3f}+-{np.std(rs):.3f} bond_MAE={np.mean(bs):.3f}")

    # Exact single-atom marginals under R ~ Uniform(SO(3)): p(x_i) = Uniform(S^2_{r_i})
    r4 = np.random.default_rng(SEED + 200)
    ref_rad = np.linalg.norm(lig, axis=1)
    fr, fb, frad = [], [], []
    for _ in range(30):
        z = r4.normal(size=lig.shape)
        sample = z / np.linalg.norm(z, axis=1, keepdims=True) * ref_rad[:, None]
        fr.append(kabsch_rmsd(sample, lig, True))
        fb.append(bond_mae(sample, lig))
        frad.append(float(np.mean(np.abs(np.linalg.norm(sample, axis=1) - ref_rad))))
    print(f"FACT_ORACLE_30: rad_MAE={np.mean(frad):.4f} SO3={np.mean(fr):.3f}+-{np.std(fr):.3f} bond_MAE={np.mean(fb):.3f}")


if __name__ == "__main__":
    main()
```

## References

- P. Vincent (2011), *A Connection Between Score Matching and Denoising Autoencoders*, Neural Computation, 23(7), 1661–1674.
- W. Kabsch (1976), *A solution for the best rotation to relate two sets of vectors*, Acta Crystallographica A, 32(5), 922–923.
- Y. Song & S. Ermon (2019), [*Generative Modeling by Estimating Gradients of the Data Distribution*](https://arxiv.org/abs/1907.05600), NeurIPS 2019.
- Y. Song & S. Ermon (2020), [*Improved Techniques for Training Score-Based Generative Models*](https://arxiv.org/abs/2006.09011), NeurIPS 2020.
- V. G. Satorras, E. Hoogeboom & M. Welling (2021), [*E(n) Equivariant Graph Neural Networks*](https://arxiv.org/abs/2102.09844), ICML 2021.
- G. Corso, H. Stärk, B. Jing, R. Barzilay & T. Jaakkola (2023), [*DiffDock: Diffusion Steps, Twists, and Turns for Molecular Docking*](https://arxiv.org/abs/2210.01776), ICLR 2023.
- Related audits on this blog: [Your Loss Converged. The Model Learned Two Numbers.](https://youngunghan.github.io/scitechblog/posts/dpm-mnist-audit/), [Numbers Eat Pipelines](https://youngunghan.github.io/scitechblog/posts/numbers-eat-pipelines/), and [Same Two Masks, HD95 of 0 mm in MedPy and 46 mm in MONAI](https://youngunghan.github.io/scitechblog/posts/hd95-medpy-monai/).
