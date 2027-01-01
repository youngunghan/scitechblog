---
title: "Lower MAPE, 2.7x Higher Cost: Auditing Forecast Metrics Under Asymmetric Rail Inventory Penalties"
date: 2027-01-01 09:00:00 +0900
categories: [AI, Railroad Science]
tags: [model-evaluation, forecasting, operations-research, rail-logistics, reproducibility, math]
description: "Optimizing MAPE, WAPE, or RMSE silently under-stocks asymmetric rail-logistics inventory. Using exact LogNormal/NegBin analytics and a strict temporal HiGHS LP experiment, this audit quantifies the (-1)-median bias, a 2.70x accuracy-cost inversion, intermittent-demand collapse (q = 0 wins WAPE & sMAPE), and heteroscedastic quantile regression."
author: seoultech
image:
  path: assets/img/posts/mape-vs-asymmetric-inventory-cost/cover.webp
  alt: "Four cards summarizing Railroad Science #3: MAPE (-1)-median bias (61.7% under-forecast at sigma=0.8), accuracy-cost inversion (cost 801.1 vs Q90 296.2, 2.70x higher), intermittent q=0 trap (p_zero=0.70, 2.96x cost vs Q95 q=11), and heteroscedastic quantile regression (Log-Space QR cuts cost 47.2% vs OLS)"
math: true
mermaid: true
cite: true
---

## Introduction

In rail maintenance depots and freight logistics, forecast errors are rarely symmetric. Over-ordering a spare axle bearing or brake module ties up capital and warehouse space ($c_o$ per unit); under-ordering delays a rolling-stock turnaround, triggers emergency air/road freight, or pulls a trainset out of service ($c_u \gg c_o$ per unit). Yet forecasting dashboards routinely select models by **MAPE**, **WAPE**, **sMAPE**, or **RMSE** — metrics that encode hidden statistical objectives far below the cost-optimal order quantity.

This post is the third entry in the **Railroad Science** evaluation-audit series (following [RTSP GOP clock drift](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/) and [event-F1 vs. Specificity](https://youngunghan.github.io/scitechblog/posts/event-f1-blind-spot-cctv-specificity/)). Rather than relying on proprietary depot data, we isolate four exact mathematical and statistical failures using closed-form distributions and a strict temporal split:

1. **The $(-1)$-median bias of MAPE** — exact LogNormal proof showing why minimizing MAPE under-forecasts the mean by $e^{-3\sigma^2/2}$ (`61.7%` too low at $\sigma = 0.8$).
2. **The accuracy–cost inversion** — where the MAPE-optimal forecast (`57.61%` MAPE) incurs **`2.70×` higher expected Newsvendor cost** than the optimal `Q90` quantile (`290.23%` MAPE), plus the Normal safety-stock crossover table.
3. **Intermittent spare-parts collapse** — where `q = 0` wins **both** WAPE (`100.00%`) and sMAPE (`60.00%`) at `p_zero = 0.70`, delivering **`0.0%` fill rate** and **`2.96×` higher cost** than `Q95` (`q = 11`).
4. **Heteroscedastic peak volatility** — where a homoscedastic empirical buffer (`OLS + Homosc. Emp Q95`) over-protects calm weeks (`100.0%` CSL) and under-protects peak weeks (`88.8%` CSL), while exact **HiGHS LP quantile regression** (`Log-Space QR`) balances both regimes (`94.1% / 94.4%`) and cuts held-out cost **`47.2%`** versus OLS.

> **Setup.** Every calculation uses 100% synthetic, deterministic data (`seed = 20270101`), Python 3.13.9, NumPy 2.3.5, and SciPy 1.16.3 (`stats` + `optimize.linprog` with HiGHS). Figures generated with Matplotlib 3.10.6 and Pillow 12.0.0 (`tools/figures/mape_asymmetric_cost.py`). Complete zero-warning runnable script in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: Why Optimizing MAPE Guarantees Under-Forecasting

For any strictly positive demand random variable $Y > 0$ with density $f(y)$, each symmetric-looking point-forecast loss has a **unique Bayes-optimal point summary** (its *elicited functional*; [Gneiting, 2011](https://doi.org/10.1198/jasa.2011.r10138)):

- **RMSE / MSE** elicits the **mean** $\mathbb{E}[Y]$.
- **MAE / WAPE** elicits the **median** $F_Y^{-1}(0.5)$.
- **MAPE** minimizes $\mathbb{E}\!\left[\frac{|Y - q|}{Y}\right]$, which is a weighted $L_1$ loss with weight $w(y) = 1/y$. Its exact minimizer is the **$(-1)$-median** — the median of the size-biased density $\tilde{f}(y) \propto f(y) / y$ ([Kolassa & Martin, 2011]).

Because weighting by $1/y$ penalizes over-forecasting small realizations far more heavily than under-forecasting large spikes, any right-skewed demand distribution pulls the MAPE-optimal forecast sharply downward.

For $Y \sim \operatorname{LogNormal}(\mu, \sigma^2)$, the tilted density $\tilde{f}(y) \propto y^{-1} f(y)$ is simply $\operatorname{LogNormal}(\mu - \sigma^2, \sigma^2)$, giving three exact closed-form optima:

$$
\hat{y}_{\text{MAPE}} = e^{\mu - \sigma^2},
\qquad
\hat{y}_{\text{MAE}} = e^{\mu},
\qquad
\hat{y}_{\text{RMSE}} = e^{\mu + \sigma^2 / 2},
\qquad
\frac{\hat{y}_{\text{MAPE}}}{\mathbb{E}[Y]} = e^{-3\sigma^2 / 2}.
$$

Sweeping demand dispersion $\sigma$ at fixed median $e^\mu = 100$ (`CV` $= \sqrt{e^{\sigma^2} - 1}$):

| $\sigma$ | CV | MAPE-opt ($e^{\mu - \sigma^2}$) | MAE/Median ($e^\mu$) | RMSE/Mean ($e^{\mu + \sigma^2/2}$) | Optimal `Q90` | Optimal `Q95` | `MAPE-opt / Mean` |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `0.2` | `0.202` | `96.08` | `100.00` | `102.02` | `129.22` | `138.95` | `0.9418` |
| `0.4` | `0.417` | `85.21` | `100.00` | `108.33` | `166.97` | `193.08` | `0.7866` |
| `0.6` | `0.658` | `69.77` | `100.00` | `119.72` | `215.75` | `268.29` | `0.5827` |
| **`0.8`** | **`0.947`** | **`52.73`** | **`100.00`** | **`137.71`** | **`278.78`** | **`372.80`** | **`0.3829`** |
| `1.0` | `1.311` | `36.79` | `100.00` | `164.87` | `360.22` | `518.03` | `0.2231` |

Even at moderate depot variability ($\sigma = 0.6$, `CV = 0.658`), the MAPE-optimal forecast sits **`41.7%` below the true mean**. At $\sigma = 0.8$, it sits **`61.7%` below the mean** — and less than one-fifth of the `90th` percentile.

```mermaid
flowchart LR
    D["Right-skewed / intermittent\nrail demand Y"] --> M{"Training / selection loss"}
    M -->|"MAPE (weight 1/y)"| B1["(-1)-median: e^(mu - sigma^2)\n61.7% below mean"]
    M -->|"WAPE / MAE"| B2["Median: q = 0 at p_zero = 0.70\n0% fill rate"]
    M -->|"RMSE / OLS"| B3["Mean: E[Y]\nignores tail & asymmetry"]
    M -->|"Pinball loss at alpha* = cu/(cu+co)"| OK["Exact Newsvendor quantile\nminimizes expected cost"]
```

**Lesson:** MAPE does not measure "percentage closeness to the average." It rewards predicting a systematically deflated $(-1)$-median, and the bias worsens exponentially with $\sigma^2$.

## Challenge 2: The Accuracy–Cost Inversion and Normal Safety-Stock Crossover

Under the classic single-period **Newsvendor** cost ([Arrow, Harris & Marschak, 1951](https://doi.org/10.2307/1906813)), ordering $q$ units against random demand $Y$ incurs asymmetric linear penalty:

$$
L(y, q) = c_u (y - q)_+ + c_o (q - y)_+,
\qquad
\alpha^* = \frac{c_u}{c_u + c_o},
\qquad
q^* = F_Y^{-1}(\alpha^*).
$$

For $Y \sim \operatorname{LogNormal}(\mu, \sigma^2)$, the expected cost has an exact closed form using the partial expectation $\mathbb{E}[Y \mathbf{1}_{\{Y \le q\}}] = \mathbb{E}[Y]\,\Phi\!\left(\frac{\ln q - \mu - \sigma^2}{\sigma}\right)$. Cross-checking exact analytics against `200,000` Monte Carlo draws at $\mu = \ln 100$, $\sigma = 0.8$, and $c_u : c_o = 9 : 1$ ($\alpha^* = 0.90$):

| Policy | Order `q` | MAPE (%) | RMSE | WAPE (%) | Cycle Service Level (`P(Y ≤ q)`) | Exact Cost | MC Cost (`200k`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`MAPE-opt`** ($e^{\mu - \sigma^2}$) | `52.73` | **`57.61%`** | `156.04` | `66.96%` | **`21.26%`** | **`801.10`** | `799.98` |
| `MAE/Median` ($e^\mu$) | `100.00` | `79.54%` | `136.24` | **`57.70%`** | `50.09%` | `547.66` | `547.22` |
| `RMSE/Mean` ($e^{\mu + \sigma^2/2}$) | `137.71` | `115.20%` | **`130.95`** | `62.27%` | `65.60%` | `428.07` | `427.80` |
| `Mean + z_0.90 · SD` *(Normal SS)* | `304.81` | `324.98%` | `212.41` | `140.73%` | `91.82%` | `298.63` | `299.09` |
| **`Newsvendor Q90` *(exact)*** | **`278.78`** | **`290.23%`** | `192.58` | `125.22%` | **`90.02%`** | **`296.17`** | `296.60` |

Every single traditional metric ranks the **worst** operational policies near the top:

- **MAPE winner (`57.61%`)** stocks out **`78.74%`** of the time and costs **`801.10`** — **`2.70×` higher** than optimal (`296.17`).
- **WAPE winner (`57.70%`)** stocks out half the time and costs **`1.85×` optimal**.
- **RMSE winner (`130.95`)** still costs **`1.45×` optimal**.
- **Exact `Q90`** looks catastrophic on every accuracy dashboard (`290.23%` MAPE, `125.22%` WAPE) precisely because it is supposed to cover the right tail.

![Two-panel figure showing exact expected Newsvendor cost versus order quantity on Panel A, and held-out operational cost versus MAPE for six Challenge-4 models on Panel B](/assets/img/posts/mape-vs-asymmetric-inventory-cost/accuracy-cost-inversion.webp)
_Panel A: Exact expected Newsvendor cost $E[9(Y-q)_+ + 1(q-Y)_+]$ for $\operatorname{LogNormal}(\ln 100, 0.8^2)$ across order quantity $q$. Panel B: Held-out operational cost ($n = 400$, strict temporal split, $c_u:c_o = 19:1$) with each bar annotated by its test MAPE — lower MAPE corresponds to dramatically higher cost._

### When Does the Textbook Normal Safety-Stock Formula Fail?

A fair question: if a depot already knows the true mean and standard deviation, isn't `Mean + z_α · SD` good enough? On a right-skewed LogNormal ($\sigma = 0.8$), Normal safety stock **does not fail uniformly** — it exhibits a clear **crossover** across service targets:

| Cost ratio $c_u : c_o$ | Target $\alpha^*$ | Normal SS `q` (`CSL`) | Exact `q*` | Normal SS Cost | Optimal Cost | Excess Cost |
|---:|---:|---:|---:|---:|---:|---:|
| `4 : 1` | `0.80` | `247.45` (`87.13%`) | `196.07` | `205.09` | `195.14` | **`+5.1%`** *(over-orders)* |
| `9 : 1` | `0.90` | `304.81` (`91.82%`) | `278.78` | `298.63` | `296.17` | `+0.8%` *(near crossover)* |
| `19 : 1` | `0.95` | `352.19` (`94.22%`) | `372.80` | `412.21` | `410.65` | `+0.4%` *(near crossover)* |
| **`99 : 1`** | **`0.99`** | **`441.05` (`96.82%`)** | **`643.07`** | **`907.54`** | **`736.23`** | **`+23.3%`** *(severe under-order)* |

Because LogNormal tails are much heavier than Gaussian tails, `Mean + z_α · SD` *over-orders* at moderate service levels (`80%`), briefly aligns near `90–95%`, and then **collapses in the extreme tail (`99%`)**, where safety-critical rolling-stock parts actually live.

**Lesson:** Evaluate point forecasts with the **same asymmetric loss** used for ordering decisions (pinball / quantile loss at $\alpha^*$), and never assume Gaussian tails above `95%` CSL.

## Challenge 3: Intermittent Spare-Parts Demand — Where `q = 0` Wins

Critical rail spare parts (traction inverters, door actuators, axle sensors) are dominated by **zero-demand weeks** ([Syntetos & Boylan, 2005](https://doi.org/10.1016/j.ijforecast.2004.10.001); [Hyndman & Koehler, 2006](https://doi.org/10.1016/j.ijforecast.2006.03.001)). Standard MAPE divides by zero and silently drops zero-demand periods, while **sMAPE** uses the standard convention `sMAPE(0, 0) = 0%`.

Consider an exact discrete depot-part PMF over $k \in \{0, 1, \dots, 199\}$ (`pmf_sum = 1.0`):

- $P(Y = 0) = 0.70$ (70% quiet weeks),
- $P(Y = k \mid Y > 0) = \operatorname{NegBin}(k - 1;\, r = 2, p = 0.25)$ (mean active burst $= 7.0$, overall $\mathbb{E}[Y] = 2.10$),
- Critical-part penalty $c_u : c_o = 19 : 1$ ($\alpha^* = 0.95$).

Because $F(10) = 0.9409 < 0.95 \le F(11) = 0.9525$, the exact integer Newsvendor optimum is **`q* = 11`**:

| Policy | Order `q` | Active MAPE (`y > 0`) | sMAPE (`0/0 → 0%`) | WAPE (%) | Fill Rate | Active Stockout (`Y > q \| Y > 0`) | Exact Cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`WAPE / MAE-opt`** | **`0`** | `100.00%` | **`60.00%`** | **`100.00%`** | **`0.0%`** | **`100.0%`** | **`39.90`** |
| `Active-only MAPE-opt` | `3` | **`59.38%`** | `161.74%` | `163.39%` | `39.7%` | `73.8%` | `26.21` |
| `Exact Mean` | `2.10` | `62.19%` | `167.10%` | `142.23%` | `28.9%` | `84.4%` | `29.87` |
| **`Newsvendor Q95`** | **`11`** | `183.45%` | `161.08%` | `445.53%` | **`89.1%`** | **`15.8%`** | **`13.46`** |

Read row 1 twice: because $P(Y = 0) = 0.70 > 0.50$, the **exact median is zero**, so predicting **"stock nothing, every single week" (`q = 0`) simultaneously wins WAPE (`100.00%`) and sMAPE (`60.00%`)**. Meanwhile, evaluating MAPE only on nonzero weeks (`y > 0`) picks `q = 3` (`59.38%`), which still stocks out on **`73.8%`** of active demand weeks. Moving to the exact `Q95` quantile (`q = 11`) blows up WAPE to `445.53%`, yet cuts expected cost by **`66.3%`** (`39.90 → 13.46`; **`2.96×` cheaper** than `q = 0`).

**Lesson:** Whenever zero-demand probability exceeds `50%`, WAPE, MAE, and sMAPE (`0/0 → 0%`) all reward **zero inventory**. Use exact discrete CDF quantiles (or Croston/SBA + bootstrapped quantile intervals) paired with fill rate and stockout cost.

## Challenge 4: Heteroscedastic Peak Volatility — Homoscedastic Safety Stock vs. Direct Quantile Regression

Real rail demand is **heteroscedastic**: variance jumps sharply during winter freezes, holiday peaks, and heavy-fleet cycles. Adding a single *constant* safety buffer to a mean forecast (the standard "predict-then-optimize" recipe) breaks under regime shifts.

To test this under a **strict temporal split** (`1,200` depot-weeks, `800` train / `400` held-out test, `seed + 400`, `40.3%` peak weeks in test, $c_u : c_o = 19 : 1$, $\alpha^* = 0.95$):

$$
\ln Y_t \mid X_t \sim \mathcal{N}(\mu_t, \sigma_t^2),
\qquad
\sigma_t = 0.25 + 0.65\,\text{peak}_t + 0.15\,\text{load}_t.
$$

We compare six models on the held-out test split, solving **exact pinball-loss quantile regression** ([Koenker & Bassett, 1978](https://doi.org/10.2307/1913643)) with SciPy's HiGHS linear-program solver — once directly on $Y$ (`Direct Linear QR`) and once on $\ln Y$ (`Log-Space QR`). Note why `exp` works cleanly for quantiles even though it biases means (Jensen's inequality): **quantiles are equivariant to strictly increasing transforms**, so $Q_\alpha(\exp Z) = \exp(Q_\alpha(Z))$.

| Model (`n = 400` held-out test) | MAPE (%) | RMSE | WAPE (%) | CSL (all / calm / peak) | Mean Cost |
|---|---:|---:|---:|---:|---:|
| `OLS (RMSE-opt)` | **`114.5%`** | **`154.2`** | **`61.4%`** | `59.2% / 52.7% / 68.9%` | `689.08` |
| `OLS + Homosc. Normal SS` | `544.3%` | `306.7` | `253.3%` | `97.0% / 100.0% / 92.5%` | `494.12` |
| `OLS + Homosc. Emp Q95` | `377.9%` | `228.0` | `174.0%` | `95.5% / 100.0% / 88.8%` | `466.74` |
| `Direct Linear QR (HiGHS LP)` | `400.0%` | `302.3` | `178.5%` | `93.8% / 92.9% / 95.0%` | **`363.76`** |
| **`Log-Space QR (exp HiGHS LP)`** | `366.4%` | `284.0` | `165.5%` | **`94.2% / 94.1% / 94.4%`** | **`363.86`** |
| `Oracle True Q95` | `409.0%` | `321.6` | `187.8%` | `95.5% / 95.4% / 95.7%` | `362.54` |

Three findings stand out:

1. **Homoscedastic buffers pass in aggregate while failing on peak weeks.** `OLS + Homosc. Emp Q95` hits `95.5%` overall CSL — looking perfectly calibrated — yet **over-stocks every single calm week (`100.0%`)** while dropping to **`88.8%` CSL during peak surges** when breakdowns actually matter.
2. **Direct quantile regression matches the oracle within `0.4%`.** Both `Direct Linear QR` (`363.76`) and `Log-Space QR` (`363.86`) sit within **`1.3` cost units (`+0.36%`)** of the true oracle (`362.54`), cutting cost **`47.2%`** vs. OLS (`689.08`) and **`22.0%`** vs. `OLS + Homosc. Emp Q95` (`466.74`).
3. **The accuracy–cost inversion holds out of sample.** `Log-Space QR` posts **`3.2×` worse MAPE** than OLS (`366.4%` vs `114.5%`) and **`1.8×` worse RMSE** (`284.0` vs `154.2`), while delivering nearly half the operational cost and balanced calm/peak coverage (`94.1% / 94.4%`).

**Lesson:** When volatility shifts with operational regime, fit **conditional quantiles directly** with pinball loss at $\alpha^*$, and always slice Cycle Service Level by calm vs. peak regime — never trust aggregate CSL alone.

## Results

| Audit check | Accuracy-metric winner | Cost-optimal policy | Cost penalty of metric winner |
|---|---|---|---:|
| LogNormal dispersion ($\sigma = 0.8$) | `MAPE-opt = 52.73` | Mean `137.71` / `Q90 = 278.78` | `61.7%` below mean |
| Asymmetric LogNormal ($c_u:c_o = 9:1$) | `MAPE-opt` (`57.61%` MAPE) | `Newsvendor Q90` (`290.23%` MAPE) | **`2.70×` (`801.10` vs `296.17`)** |
| Normal SS tail check ($c_u:c_o = 99:1$) | `Mean + z_0.99 · SD` (`96.82%` CSL) | Exact `Q99` (`643.07`) | **`+23.3%` (`907.54` vs `736.23`)** |
| Intermittent parts (`p_zero = 0.70`, $19:1$) | `q = 0` (`WAPE 100%`, `sMAPE 60%`) | `Newsvendor Q95` (`q = 11`) | **`2.96×` (`39.90` vs `13.46`)** |
| Heteroscedastic held-out ($n = 400$, $19:1$) | `OLS` (`114.5%` MAPE, `154.2` RMSE) | `Log-Space QR` (`366.4%` MAPE) | **`1.89×` (`689.08` vs `363.86`)** |

## What Didn't Work / Limitations

- **Single-period cost, no lead-time or multi-echelon coupling:** The Newsvendor objective models one-period underage/overage without holding carryover, repairable rotable loops, minimum order quantities, or batch-size constraints. Real rail depots add positive lead times $L$ (requiring quantile forecasts of *lead-time demand* $\sum_{t=1}^L Y_t$) and depot-level capacity limits.
- **Exact quantile regression scales via LP, not SGD here:** HiGHS handles $n = 800, p = 5$ in milliseconds; large multi-SKU networks require gradient-boosted pinball objectives or neural multi-quantile heads with conformal recalibration.
- **Synthetic proxy, not real operator costs:** Estimating true shortage cost $c_u$ (train cancellation penalties, emergency leasing, passenger disruption) is often harder than fitting the quantile model — sensitivity sweeps across plausible $c_u / c_o$ ratios should accompany every deployment.

## Conclusion

1. **Never pick an inventory forecast by MAPE, WAPE, or sMAPE alone.** MAPE silently elicits the $(-1)$-median (`61.7%` below the mean at $\sigma = 0.8$), and `q = 0` wins both WAPE and sMAPE on intermittent spare parts.
2. **Expect accuracy–cost inversion.** Under $c_u : c_o = 9:1$, the `Q90` optimum raises MAPE from `57.6%` to `290.2%` while cutting expected cost **`2.70×`**.
3. **Check regime-sliced service levels, not aggregate averages.** Homoscedastic safety stock reported `95.5%` overall CSL while dropping to `88.8%` during peak volatility; `Log-Space QR` delivered `94.1%` calm / `94.4%` peak and beat OLS cost by **`47.2%`**.
4. **Match the training loss to the decision rule.** Score every forecasting pipeline with **pinball loss at $\alpha^* = c_u / (c_u + c_o)$**, realized operational cost, fill rate, and regime-sliced CSL.

## Reproduction

Save the script below as `mape_asymmetric_cost_repro.py` and run `python3 -W error mape_asymmetric_cost_repro.py` (requires `numpy` and `scipy`; runs cleanly with zero warnings):

```python
"""Deterministic synthetic audit: MAPE/WAPE/RMSE vs asymmetric rail inventory cost."""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix, eye, hstack
from scipy.stats import nbinom, norm

SEED = 20270101


def exact_nv_cost_lognormal(q: float, mu: float, sig: float, cu: float, co: float) -> float:
    m = math.exp(mu + 0.5 * sig ** 2)
    z = (math.log(q) - mu) / sig
    p_le = float(norm.cdf(z))
    ey_le = m * float(norm.cdf(z - sig))
    return cu * ((m - ey_le) - q * (1.0 - p_le)) + co * (q * p_le - ey_le)


def fit_quantile_lp(x_mat: np.ndarray, y_vec: np.ndarray, tau: float) -> np.ndarray:
    n, p = x_mat.shape
    c = np.concatenate([np.zeros(p), np.full(n, tau), np.full(n, 1.0 - tau)])
    a_eq = hstack([csc_matrix(x_mat), eye(n, format="csc"), -eye(n, format="csc")], format="csc")
    bounds = [(None, None)] * p + [(0.0, None)] * (2 * n)
    res = linprog(c, A_eq=a_eq, b_eq=y_vec, bounds=bounds, method="highs")
    assert res.success, res.message
    return res.x[:p]


def main() -> None:
    mu = math.log(100.0)
    for sig in (0.2, 0.4, 0.6, 0.8, 1.0):
        ym = math.exp(mu - sig ** 2)
        mean = math.exp(mu + 0.5 * sig ** 2)
        cv = math.sqrt(math.exp(sig ** 2) - 1.0)
        print(f"CH1 sig={sig:.1f} CV={cv:.3f} MAPE_opt={ym:.2f} Mean={mean:.2f} ratio={ym/mean:.4f}")

    rng = np.random.default_rng(SEED)
    sig, cu, co = 0.8, 9.0, 1.0
    alpha = cu / (cu + co)
    y = rng.lognormal(mean=mu, sigma=sig, size=200_000)
    mean_t = math.exp(mu + 0.5 * sig ** 2)
    sd_t = mean_t * math.sqrt(math.exp(sig ** 2) - 1.0)
    for name, q in (
        ("MAPE_opt", math.exp(mu - sig ** 2)),
        ("MAE_Med", math.exp(mu)),
        ("RMSE_Mean", mean_t),
        ("Normal_SS", mean_t + float(norm.ppf(alpha)) * sd_t),
        ("Q90_opt", math.exp(mu + sig * float(norm.ppf(alpha)))),
    ):
        mape = float(np.mean(np.abs(y - q) / y) * 100.0)
        rmse = math.sqrt(float(np.mean((y - q) ** 2)))
        wape = float(np.sum(np.abs(y - q)) / np.sum(y) * 100.0)
        csl = float(np.mean(y <= q) * 100.0)
        c_ex = exact_nv_cost_lognormal(q, mu, sig, cu, co)
        c_mc = float(np.mean(cu * np.maximum(y - q, 0.0) + co * np.maximum(q - y, 0.0)))
        print(f"CH2 {name}: q={q:.2f} MAPE={mape:.2f}% RMSE={rmse:.2f} WAPE={wape:.2f}% CSL={csl:.2f}% Ex={c_ex:.2f} MC={c_mc:.2f}")

    for cu_t in (4.0, 9.0, 19.0, 99.0):
        a = cu_t / (cu_t + 1.0)
        qn = mean_t + float(norm.ppf(a)) * sd_t
        qe = math.exp(mu + sig * float(norm.ppf(a)))
        cn = exact_nv_cost_lognormal(qn, mu, sig, cu_t, 1.0)
        ce = exact_nv_cost_lognormal(qe, mu, sig, cu_t, 1.0)
        csl_n = float(norm.cdf((math.log(qn) - mu) / sig) * 100.0)
        print(f"CH2_NORM ratio={cu_t:.0f}:1 q_norm={qn:.2f} CSL={csl_n:.2f}% q_ex={qe:.2f} excess={(cn/ce-1)*100:.1f}%")

    ks = np.arange(0, 200)
    pmf = np.zeros_like(ks, dtype=float)
    pmf[0] = 0.70
    pmf[1:] = 0.30 * nbinom.pmf(ks[1:] - 1, n=2, p=0.25)
    pos_k, pos_p = ks[1:], pmf[1:] / 0.30
    mean_ex = float(np.sum(pmf * ks))
    for name, q in (("q0", 0.0), ("q3", 3.0), ("mean", mean_ex), ("q11", 11.0)):
        c_ex = float(np.sum(pmf * (19.0 * np.maximum(ks - q, 0.0) + np.maximum(q - ks, 0.0))))
        wape_ex = float(np.sum(pmf * np.abs(ks - q)) / mean_ex * 100.0)
        mape_ex = float(np.sum(pos_p * np.abs(pos_k - q) / pos_k) * 100.0)
        denom = ks + q
        smape_terms = np.divide(2.0 * np.abs(ks - q), denom, out=np.zeros_like(denom, dtype=float), where=denom > 0)
        smape_ex = float(np.sum(pmf * smape_terms) * 100.0)
        fill_ex = float((1.0 - np.sum(pmf * np.maximum(ks - q, 0.0)) / mean_ex) * 100.0)
        act_so = float(np.sum(pos_p[pos_k > q]) * 100.0)
        print(f"CH3 {name}: q={q:.2f} MAPE+={mape_ex:.2f}% sMAPE={smape_ex:.2f}% WAPE={wape_ex:.2f}% Fill={fill_ex:.1f}% ActSO={act_so:.1f}% Cost={c_ex:.2f}")

    rng4 = np.random.default_rng(SEED + 400)
    t_len = 1200
    t = np.arange(t_len)
    s_sin, s_cos = np.sin(2.0 * np.pi * t / 52.0), np.cos(2.0 * np.pi * t / 52.0)
    peak = (s_cos > 0.35).astype(float)
    load = np.clip(0.5 + 0.25 * s_cos + rng4.normal(0.0, 0.15, size=t_len), 0.05, 1.2)
    x_all = np.column_stack([np.ones(t_len), load, peak, s_sin, s_cos])
    mu_t = 3.8 + 0.9 * load + 0.35 * peak + 0.25 * s_sin
    sig_t = 0.25 + 0.65 * peak + 0.15 * load
    y_all = np.exp(mu_t + sig_t * rng4.normal(size=t_len))
    x_tr, y_tr, x_te, y_te, pk_te = x_all[:800], y_all[:800], x_all[800:], y_all[800:], peak[800:]
    a4 = 19.0 / 20.0
    b_ols, *_ = np.linalg.lstsq(x_tr, y_tr, rcond=None)
    p_ols = np.maximum(x_te @ b_ols, 1.0)
    resid = y_tr - x_tr @ b_ols
    models = (
        ("OLS", p_ols),
        ("OLS_NormSS", np.maximum(p_ols + float(norm.ppf(a4)) * float(np.std(resid, ddof=5)), 1.0)),
        ("OLS_EmpQ95", np.maximum(p_ols + float(np.quantile(resid, a4)), 1.0)),
        ("QR_Linear", np.maximum(x_te @ fit_quantile_lp(x_tr, y_tr, a4), 1.0)),
        ("QR_Log", np.exp(x_te @ fit_quantile_lp(x_tr, np.log(y_tr), a4))),
        ("Oracle_Q95", np.exp(mu_t[800:] + sig_t[800:] * float(norm.ppf(a4)))),
    )
    for name, pred in models:
        mape = float(np.mean(np.abs(y_te - pred) / y_te) * 100.0)
        rmse = math.sqrt(float(np.mean((y_te - pred) ** 2)))
        wape = float(np.sum(np.abs(y_te - pred)) / np.sum(y_te) * 100.0)
        cost = float(np.mean(19.0 * np.maximum(y_te - pred, 0.0) + np.maximum(pred - y_te, 0.0)))
        c_all = float(np.mean(y_te <= pred) * 100.0)
        c_clm = float(np.mean(y_te[pk_te == 0] <= pred[pk_te == 0]) * 100.0)
        c_pk = float(np.mean(y_te[pk_te == 1] <= pred[pk_te == 1]) * 100.0)
        print(f"CH4 {name}: MAPE={mape:.1f}% RMSE={rmse:.1f} WAPE={wape:.1f}% CSL={c_all:.1f}/{c_clm:.1f}/{c_pk:.1f}% Cost={cost:.2f}")


if __name__ == "__main__":
    main()
```

## References

- K. J. Arrow, T. Harris & J. Marschak (1951), [*Optimal Inventory Policy*](https://doi.org/10.2307/1906813), Econometrica, 19(3), 250–272.
- R. Koenker & G. Bassett (1978), [*Regression Quantiles*](https://doi.org/10.2307/1913643), Econometrica, 46(1), 33–50.
- A. A. Syntetos & J. E. Boylan (2005), [*The accuracy of intermittent demand estimates*](https://doi.org/10.1016/j.ijforecast.2004.10.001), International Journal of Forecasting, 21(2), 303–314.
- R. J. Hyndman & A. B. Koehler (2006), [*Another look at measures of forecast accuracy*](https://doi.org/10.1016/j.ijforecast.2006.03.001), International Journal of Forecasting, 22(4), 679–688.
- T. Gneiting (2011), [*Making and Evaluating Point Forecasts*](https://doi.org/10.1198/jasa.2011.r10138), Journal of the American Statistical Association, 106(494), 746–762.
- S. Kolassa & R. Martin (2011), *Percentage Errors Can Ruin Your Day (and Rolling the Dice Shows How)*, Foresight: The International Journal of Applied Forecasting, 23, 21–29.
- Related Railroad Science posts on this blog: [Why RTSP Reconnects Shift Event Timestamps by Whole GOPs](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/) and [Why F1 = 90% on Event-Only Clips Still Fails in Rail CCTV](https://youngunghan.github.io/scitechblog/posts/event-f1-blind-spot-cctv-specificity/).
