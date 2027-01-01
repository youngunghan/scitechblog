---
title: "Same Solver, One-Third the LP Gap — and Why Naive 2-opt Makes Asymmetric VRP Routes Worse"
date: 2027-01-01 10:00:00 +0900
categories: [AI, Railroad Science]
tags: [operations-research, vehicle-routing, milp, heuristics, rail-logistics, reproducibility]
description: "Comparing HiGHS exact MILP formulations (MTZ vs. Single-Commodity Flow) against Clarke-Wright + local search on synthetic rail-feeder CVRP reveals a 3.0x LP-gap split at N=16, a naive symmetric 2-opt bug that worsens directed routes by +9.2%, and a bin-packing fleet-cap failure where Clarke-Wright needs 5 wagons despite total demand fitting in 4."
author: seoultech
image:
  path: assets/img/posts/cvrp-milp-mtz-scf-asymmetric-2opt/cover.webp
  alt: "Four cards summarizing Railroad Science #4: MTZ vs SCF LP gap on N=16 (31.1% vs 10.2%, 3.0x tighter), heuristics vs exact SCF (CW+LS 0.0-2.4% gap on N=8..16, scales to N=40), asymmetric 2-opt bug (CW 518.3 to 565.9, +9.2% worse), and bin-packing fleet trap (sum d=38 <= 4x10 where CW needs K=5 while SCF K<=4 finds 346.6)"
math: true
mermaid: true
cite: true
---

## Introduction

When rail-feeder shuttle dispatchers or freight depot planners move from spreadsheets to an optimization solver, the first instinct is often to copy a textbook **MTZ (Miller–Tucker–Zemlin)** formulation into a MILP solver — or to run **Clarke–Wright Savings** followed by a standard **2-opt** loop. On small symmetric test cases, both look fine. Under real operational constraints (tighter fleet caps, uphill/one-way directed travel times, and growing station counts), **three silent failure modes** show up immediately.

This post is the fourth entry in the **Railroad Science** evaluation-audit series (after [RTSP GOP clock drift](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/), [event-F1 vs. Specificity](https://youngunghan.github.io/scitechblog/posts/event-f1-blind-spot-cctv-specificity/), and [MAPE vs. asymmetric inventory cost](https://youngunghan.github.io/scitechblog/posts/mape-vs-asymmetric-inventory-cost/)). Using only `numpy` and `scipy.optimize.milp` (**HiGHS**; [Huangfu & Hall, 2018](https://doi.org/10.1007/s12532-017-0130-5)) on 100% synthetic Capacitated VRP ([Dantzig & Ramser, 1959](https://doi.org/10.1287/mnsc.6.1.80)) instances:

1. **Formulation dominates solver speed:** Keeping HiGHS identical, **Single-Commodity Flow (SCF)** shrinks the LP relaxation gap up to **`3.0×`** versus MTZ (`31.1% → 10.2%` at `N = 16`).
2. **Heuristics scale cleanly — with caveats:** **Clarke–Wright + 2-opt/Relocate/Swap (`CW+LS`)** matches exact SCF optima on `N = 8..14` (`0.00%` gap) and stays within `2.44%` on `N = 15..16` while scaling effortlessly to `N = 40`.
3. **Symmetric 2-opt silently corrupts directed networks:** When $c_{ij} \ne c_{ji}$, the textbook boundary-only 2-opt delta ignores reversed interior edges — accepting **`3` cost-increasing moves** on `CW-init` and making the route **`+9.2%` worse** (`518.33 → 565.87`).
4. **Distance-first savings fail bin-packing fleet caps:** Even when $\sum d_i = 38 \le 4 \times 10$, greedy `CW` merges remote clusters early and requires **`K = 5` wagons** (infeasible for a 4-wagon fleet), while constrained `SCF (K ≤ 4)` finds the exact feasible optimum (`346.57`).

> **Setup.** 100% synthetic, deterministic instances (`seed = 20270102`), Python 3.13.9, NumPy 2.3.5, SciPy 1.16.3 (`HiGHS` MILP). Figures rendered with Matplotlib 3.10.6 and Pillow 12.0.0 (`tools/figures/cvrp_solver_audit.py`). Complete zero-warning runnable script in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: Same Solver, 3× Tighter LP Relaxation (MTZ vs. SCF)

Both exact formulations operate on binary arc variables $x_{ij} \in \{0, 1\}$ ($i \ne j$), enforce degree `1` at every customer $i \in \{1, \dots, N\}$, balance depot flow ($\sum_j x_{0j} = \sum_j x_{j0} \ge \lceil \sum_i d_i / Q \rceil$), and eliminate subtours while respecting vehicle capacity $Q$:

- **MTZ ([Miller, Tucker & Zemlin, 1960](https://doi.org/10.1145/321043.321046)):** Adds $N$ continuous cumulative-load variables $u_i \in [d_i, Q]$ with lifted big-$M$ constraints:
  $$
  u_i - u_j + Q\,x_{ij} \le Q - d_j \qquad (i \ne j \in \{1, \dots, N\}).
  $$
  Because the coefficient $Q$ weakens fractional solutions, LP relaxations stay far below the true integer optimum.
- **Single-Commodity Flow (SCF; Gavish & Graves, 1978):** Adds continuous commodity-flow variables $f_{ij} \ge 0$ carrying remaining load along each arc, with flow conservation and tight linking bounds:
  $$
  \sum_{j} f_{ji} - \sum_{j} f_{ij} = d_i,
  \qquad
  d_j\,x_{ij} \le f_{ij} \le (Q - d_i)\,x_{ij},
  \qquad
  f_{i0} = 0.
  $$

```mermaid
flowchart LR
    P["CVRP instance\n(depot 0, N stations, cap Q)"] --> M{"Subtour & capacity\nformulation"}
    M -->|"MTZ: big-Q load vars"| L1["Weak LP bound\n(gap 10.7%–31.1%)"]
    M -->|"SCF: flow conservation"| L2["Tight LP bound\n(gap 3.8%–11.6%)"]
    L1 --> S["Same HiGHS B&B solver\n(MTZ stalls at N=14)"]
    L2 --> OK["Proves exact optimum\nthrough N=16"]
```

Deterministic LP bounds, LP relaxation gaps $\big(1 - \text{LP}/\text{opt}\big) \times 100\%$, and proven integer optima (`Q = 12`, `seed = 20270102 + N`):

| `N` | $\sum d_i$ | $K_{\min}$ | Exact Opt (`SCF`) | `MTZ` LP Bound | `MTZ` LP Gap | `SCF` LP Bound | `SCF` LP Gap | Gap Ratio (`MTZ / SCF`) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `8` | `22` | `2` | `286.17` | `255.45` | `10.7%` | `275.42` | **`3.8%`** | `2.8×` |
| `10` | `33` | `3` | `332.32` | `282.42` | `15.0%` | `306.87` | **`7.7%`** | `1.9×` |
| `12` | `44` | `4` | `337.33` | `262.84` | `22.1%` | `316.50` | **`6.2%`** | **`3.6×`** |
| `14` | `36` | `3` | `352.07` | `266.37` | `24.3%` | `311.13` | **`11.6%`** | `2.1×` |
| `15` | `52` | `5` | `477.50` | `405.63` | `15.1%` | `441.95` | **`7.4%`** | `2.0×` |
| **`16`** | `48` | `4` | **`421.67`** | `290.74` | **`31.1%`** | `378.47` | **`10.2%`** | **`3.0×`** |

*(Hardware-dependent illustration from local runs on Windows/SciPy 1.16.3: at `N = 14`, MTZ hit the `10.0 s` time limit without proving optimality while SCF solved to proven optimality in `~1.0 s`; at `N = 16`, SCF finished in `~3.4 s`. Wall-clock timings vary by CPU, whereas the LP bounds and gaps above are deterministic.)*

**Lesson:** Before paying for a commercial MILP solver or abandoning exact optimization, tighten your formulation. Replacing MTZ with SCF cuts the LP gap by `1.9×–3.6×` using the exact same open-source HiGHS solver ([Laporte, 1992](https://doi.org/10.1016/0377-2217(92)90192-C)).

## Challenge 2: Exact MILP vs. Heuristics Across Scale (`N = 8..40`)

How close are classic constructive + local-search heuristics to proven exact optima on the same Euclidean instances (`Q = 12`)?

- **`NN` (Nearest Neighbor):** Greedily visits the closest feasible unvisited station.
- **`CW` ([Clarke & Wright, 1964](https://doi.org/10.1287/opre.12.4.568)):** Merges route tail $i$ to route head $j$ in descending order of saving $s_{ij} = c_{i,0} + c_{0,j} - c_{i,j}$.
- **`CW + 2-opt`:** Applies intra-route segment reversal.
- **`CW + LS`:** Iterates intra-route 2-opt, inter-/intra-route 1-customer `Relocate`, and inter-route `1-1 Swap` to local optimality.

| `N` | `NN` (`K`) | `CW` (`K`) | `CW + 2-opt` | `CW + LS` (`K`) | Exact `SCF` Opt | `NN` Gap | `CW+LS` Gap |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `8` | `339.36` (`2`) | `294.36` (`2`) | `294.36` | `286.17` (`2`) | `286.17` | `+18.59%` | **`0.00%`** |
| `10` | `400.57` (`3`) | `332.51` (`3`) | `332.51` | `332.32` (`3`) | `332.32` | `+20.54%` | **`0.00%`** |
| `12` | `378.27` (`4`) | `337.33` (`4`) | `337.33` | `337.33` (`4`) | `337.33` | `+12.14%` | **`0.00%`** |
| `14` | `388.55` (`4`) | `355.07` (`4`) | `352.07` | `352.07` (`4`) | `352.07` | `+10.36%` | **`0.00%`** |
| `15` | `502.96` | `489.15` | — | `489.15` | `477.50` | `+5.33%` | **`+2.44%`** |
| `16` | `484.59` | `434.99` | — | `430.14` | `421.67` | `+14.92%` | **`+2.01%`** |
| `25` | `739.48` (`7`) | `542.33` (`6`) | `542.33` | `537.30` (`6`) | *(unsolved)* | — | *(−27.3% vs NN)* |
| `40` | `1,329.38` (`12`) | `1,022.39` (`12`) | `1,022.39` | **`985.00`** (`12`) | *(unsolved)* | — | *(−25.9% vs NN)* |

**Lesson:** On small instances (`N ≤ 16`), exact SCF gives you both the schedule *and* a true optimality certificate to calibrate heuristics. Once `N` grows past `~20`, `CW + LS` stays within a few percent at millisecond cost — saving **`25.9%–27.3%`** over naive Nearest Neighbor.

## Challenge 3: The Asymmetric Travel-Time Trap — Naive 2-opt Makes Routes Worse

Real rail-feeder networks are **directed and asymmetric** ($c_{ij} \ne c_{ji}$): uphill grades, one-way arterial corridors, junction turn restrictions, and directional congestion break Euclidean symmetry.

When 2-opt reverses a sub-path $[v_i, v_{i+1}, \dots, v_j]$, it does **not** merely swap the two boundary arcs $(v_{i-1}, v_i)$ and $(v_j, v_{j+1})$ — it **reverses every interior arc** inside $[v_i, \dots, v_j]$:

$$
\Delta_{\text{dir}}(i, j)
= \underbrace{\big(c_{v_{i-1}, v_j} + c_{v_i, v_{j+1}} - c_{v_{i-1}, v_i} - c_{v_j, v_{j+1}}\big)}_{\Delta_{\text{sym}} \text{ (boundary-only — wrong when } c_{ij} \ne c_{ji}\text{!)}}
\;+\;
\underbrace{\sum_{k=i}^{j-1} \big(c_{v_{k+1}, v_k} - c_{v_k, v_{k+1}}\big)}_{\text{interior reversal term}}.
$$

Omitting the interior reversal term turns a hill-climbing optimizer into a **silent route-degrader**. On our synthetic directed feeder network (`N = 20, Q = 40`, `seed + 300`, multiplicative asymmetry plus eastbound corridor factor `1.45` vs westbound `0.80`):

| Initializer | Initial Cost (`K`) | Naive Sym 2-opt (cost, Δ, bad moves) | Asymmetry-Aware 2-opt (cost, Δ, moves) |
|---|---:|---:|---:|
| `NN-init` | `624.75` (`3`) | **`637.56` (`+12.81`, `3` worse moves!)** | **`591.12` (`−33.63`, `5` moves)** |
| **`CW-init`** | **`518.33` (`3`)** | **`565.87` (`+47.54`, `+9.2%`, `3` worse moves!)** | **`493.67` (`−24.66`, `4` moves)** |

![Two-panel figure comparing MTZ vs SCF LP relaxation gaps across N=8..16 in Panel A, and directed asymmetric CVRP 2-opt route costs for NN-init and CW-init in Panel B](/assets/img/posts/cvrp-milp-mtz-scf-asymmetric-2opt/cvrp-lp-gap-and-asymmetric-2opt.webp)
_Panel A: Deterministic LP relaxation gap $(1 - \text{LP}/\text{opt}) \times 100\%$ for MTZ vs. Single-Commodity Flow across `N = 8..16` (same HiGHS solver). Panel B: On a directed asymmetric feeder network (`N = 20, Q = 40`), boundary-only 2-opt accepts cost-increasing moves and degrades `CW-init` by `+47.5` (`+9.2%`), while asymmetry-aware 2-opt cuts cost by `-24.7`._

Note the subtle trap: **naive 2-opt does not throw an exception or return an infeasible route.** Every capacity constraint still holds and every station is still visited once — the objective just silently drifts worse by `+9.2%`.

**Lesson:** Always assert `assert new_cost < old_cost - 1e-9` around every local-search move in unit tests, and test every routing move on a deliberately asymmetric matrix ($c_{ij} \ne c_{ji}$) where interior reversals carry opposite sign.

## Challenge 4: The Bin-Packing Fleet-Cap Trap (`sum d ≤ K · Q` Is Not Enough)

Suppose a depot has **`K = 4` shuttle wagons**, each with capacity **`Q = 10`**, serving 8 stations whose total demand is `38` — strictly below the fleet capacity `4 × 10 = 40`. Consider demands `[6, 6, 6, 4, 4, 4, 4, 4]` where two remote pairs of `4`-demand stations sit right next to each other (yielding huge Clarke–Wright distance savings):

| Solver | Wagons Used (`K`) | Feasible for `K ≤ 4`? | Total Cost | Route Loads |
|---|---:|:---:|---:|---|
| **`CW` (distance-first savings)** | **`5`** | **No (INFEASIBLE)** | `318.40` | `[10, 6, 6, 8, 8]` |
| `NN` (nearest neighbor) | `4` | Yes | `371.97` (`+7.3%`) | `[10, 10, 10, 8]` |
| `SCF` (unconstrained `K`) | `5` | No | **`318.40`** | *(matches CW unconstrained opt)* |
| **`SCF` (constrained `K ≤ 4`)** | **`4`** | **Yes (exact opt)** | **`346.57`** | *(+`28.17` / `+8.8%` price of fleet cap)* |

Why did `CW` break? Merging the two tightly clustered `4 + 4 = 8` pairs immediately leaves three `6`-demand stations and only one remaining `4` — **impossible to pack into `4` wagons** even though `[6+4, 6+4, 6+4, 4+4]` exists! Adding a `K ≤ 4` cap raises optimal distance from `318.40` to `346.57` (`+8.8%`), and only the exact constrained MILP proves that `346.57` is optimal under the real fleet limit.

**Lesson:** A heuristic minimizing distance alone can violate a hard fleet-size constraint even when aggregate demand fits comfortably inside $K \cdot Q$. Check feasibility explicitly, penalize extra vehicles hierarchically, or solve the bin-packing-coupled fleet limit with MILP.

## Results

| Audit check | Naive / Baseline | Improved / Exact | Impact |
|---|---:|---:|---|
| LP relaxation gap (`N = 16`, HiGHS) | `MTZ = 31.1%` | **`SCF = 10.2%`** | **`3.0×` tighter LP bound** |
| Optimality gap (`N = 8..16`) | `NN = +5.3% to +20.5%` | **`CW + LS = 0.00% to +2.44%`** | Near-optimal; scales to `N = 40` (`-25.9%` vs NN) |
| Directed `CW-init` 2-opt (`N = 20`) | Naive sym: `565.87` (`+47.54`) | **Aware: `493.67` (`−24.66`)** | **`72.20` cost swing** from 1 bug |
| Fleet-cap feasibility (`sum d=38, K≤4`) | `CW`: `K = 5` (infeasible) | **`SCF (K≤4)`: `346.57`** | `+8.8%` exact price of `K ≤ 4` cap |

## What Didn't Work / Limitations

- **Still synthetic, no time windows or rail headway constraints:** This audit covers Capacitated VRP (CVRP). Adding hard time windows (VRPTW), split deliveries, or rail block-signaling headways requires additional constraints (or Branch-and-Price / ALNS / dedicated engines such as OR-Tools or VROOM).
- **Exact SCF does not scale indefinitely:** Branch-and-bound on plain SCF slows down steeply past `N ≈ 20–25` without cutting planes (rounded capacity inequalities), column generation, or warm-started incumbents.
- **No claim on general wall-clock speedups:** Solve times depend on CPU architecture, thread count, and HiGHS version; the deterministic comparison metric here is the **LP relaxation gap** and **exact objective cost**.

## Conclusion

1. **Swap formulations before blaming your solver.** Moving from MTZ to Single-Commodity Flow on identical HiGHS software cuts the LP relaxation gap **`1.9×–3.6×`**.
2. **Audit every local-search delta on asymmetric matrices.** Boundary-only 2-opt silently accepts cost-increasing moves and worsened directed `CW-init` routes by **`+9.2%`**.
3. **Never assume $\sum d_i \le KQ$ guarantees a feasible heuristic schedule.** Greedy distance savings trapped `CW` at `K = 5` wagons on an 8-station instance that packs cleanly into `4`.
4. **Pair exact MILP and heuristics.** Use exact SCF to certify small benchmarks and expose feasibility traps; deploy validated, asymmetry-aware `CW + LS` for larger operational instances.

## Reproduction

Save the script below as `cvrp_solver_audit_repro.py` and run `python3 -W error cvrp_solver_audit_repro.py` (requires `numpy` and `scipy`; runs cleanly in ~8 seconds with zero warnings):

```python
"""Deterministic synthetic CVRP audit: MTZ vs SCF, heuristics, asymmetry, fleet cap."""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

SEED = 20270102


def make_cvrp(n_cust: int, cap: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    coords = np.zeros((n_cust + 1, 2))
    coords[1:] = rng.uniform(-40.0, 40.0, size=(n_cust, 2))
    dem = np.zeros(n_cust + 1, dtype=int)
    dem[1:] = rng.integers(1, max(2, cap // 2), size=n_cust)
    diff = coords[:, None, :] - coords[None, :, :]
    dist = np.hypot(diff[:, :, 0], diff[:, :, 1])
    np.fill_diagonal(dist, 0.0)
    return coords, dem, dist


def route_cost(r: list[int], dist: np.ndarray) -> float:
    return 0.0 if not r else float(dist[0, r[0]] + dist[r[-1], 0] + sum(dist[a, b] for a, b in zip(r, r[1:])))


def total_cost(routes: list[list[int]], dist: np.ndarray) -> float:
    return sum(route_cost(r, dist) for r in routes)


def nearest_neighbor(dist: np.ndarray, dem: np.ndarray, cap: int) -> list[list[int]]:
    unvis, routes = set(range(1, len(dem))), []
    while unvis:
        cur, load, r = 0, 0, []
        while (feas := [j for j in unvis if load + int(dem[j]) <= cap]):
            nxt = min(feas, key=lambda j: (dist[cur, j], j))
            r.append(nxt); unvis.remove(nxt); load += int(dem[nxt]); cur = nxt
        routes.append(r)
    return routes


def clarke_wright(dist: np.ndarray, dem: np.ndarray, cap: int) -> list[list[int]]:
    n = len(dem)
    routes = {i: [i] for i in range(1, n)}
    loads = {i: int(dem[i]) for i in range(1, n)}
    owner = {i: i for i in range(1, n)}
    savings = sorted(
        ((float(dist[i, 0] + dist[0, j] - dist[i, j]), i, j)
         for i in range(1, n) for j in range(1, n) if i != j and dist[i, 0] + dist[0, j] - dist[i, j] > 0.0),
        key=lambda t: (-t[0], t[1], t[2]),
    )
    for _, i, j in savings:
        ri, rj = owner[i], owner[j]
        if ri == rj or routes[ri][-1] != i or routes[rj][0] != j or loads[ri] + loads[rj] > cap:
            continue
        routes[ri].extend(routes[rj]); loads[ri] += loads[rj]
        for u in routes[rj]:
            owner[u] = ri
        del routes[rj], loads[rj]
    return list(routes.values())


def two_opt_route(route: list[int], dist: np.ndarray, aware: bool = True, max_iters: int = 100) -> tuple[list[int], int]:
    r, m, iters = list(route), len(route), 0
    while iters < max_iters:
        improved = False
        for i in range(m - 1):
            for j in range(i + 1, m):
                pi, nj = (0 if i == 0 else r[i - 1]), (0 if j == m - 1 else r[j + 1])
                delta = float((dist[pi, r[j]] + dist[r[i], nj]) - (dist[pi, r[i]] + dist[r[j], nj]))
                if aware:
                    delta += float(sum(dist[r[k + 1], r[k]] - dist[r[k], r[k + 1]] for k in range(i, j)))
                if delta < -1e-9:
                    r[i:j + 1] = r[i:j + 1][::-1]; iters += 1; improved = True; break
            if improved:
                break
        if not improved:
            break
    return r, iters


def relocate_and_swap(routes: list[list[int]], dist: np.ndarray, dem: np.ndarray, cap: int) -> list[list[int]]:
    rs = [list(r) for r in routes]
    while True:
        improved = False
        for idx in range(len(rs)):
            nr, cnt = two_opt_route(rs[idx], dist, True)
            if cnt > 0 and route_cost(nr, dist) < route_cost(rs[idx], dist) - 1e-9:
                rs[idx] = nr; improved = True
        best_gain, best = 1e-9, None
        loads = [sum(int(dem[u]) for u in r) for r in rs]
        bcs = [route_cost(r, dist) for r in rs]
        for a in range(len(rs)):
            for i in range(len(rs[a])):
                u, du = rs[a][i], int(dem[rs[a][i]])
                ra_n = rs[a][:i] + rs[a][i + 1:]; ca_n = route_cost(ra_n, dist)
                for b in range(len(rs)):
                    if a != b and loads[b] + du > cap:
                        continue
                    tr = ra_n if a == b else rs[b]
                    old_p = bcs[a] if a == b else bcs[a] + bcs[b]
                    for pos in range(len(tr) + 1):
                        if a == b and pos == i:
                            continue
                        rb_n = tr[:pos] + [u] + tr[pos:]
                        new_p = route_cost(rb_n, dist) if a == b else ca_n + route_cost(rb_n, dist)
                        if old_p - new_p > best_gain:
                            best_gain, best = old_p - new_p, (a, b, ra_n, rb_n)
        for a in range(len(rs)):
            for b in range(a + 1, len(rs)):
                old_p = bcs[a] + bcs[b]
                for i in range(len(rs[a])):
                    u, du = rs[a][i], int(dem[rs[a][i]])
                    for j in range(len(rs[b])):
                        v, dv = rs[b][j], int(dem[rs[b][j]])
                        if loads[a] - du + dv > cap or loads[b] - dv + du > cap:
                            continue
                        ra_n = rs[a][:i] + [v] + rs[a][i + 1:]
                        rb_n = rs[b][:j] + [u] + rs[b][j + 1:]
                        if old_p - (route_cost(ra_n, dist) + route_cost(rb_n, dist)) > best_gain:
                            best_gain, best = old_p - (route_cost(ra_n, dist) + route_cost(rb_n, dist)), (a, b, ra_n, rb_n)
        if best is not None:
            a, b, ra_n, rb_n = best
            if a == b:
                rs[a] = rb_n
            else:
                rs[a], rs[b] = ra_n, rb_n
            rs = [r for r in rs if r]; improved = True
        if not improved:
            break
    return rs


def solve_mtz_lp(dist: np.ndarray, dem: np.ndarray, cap: int) -> float:
    n = len(dem); arcs = [(i, j) for i in range(n) for j in range(n) if i != j]
    ai = {a: k for k, a in enumerate(arcs)}; na = len(arcs); nv = na + n - 1
    c = np.zeros(nv)
    for k, (i, j) in enumerate(arcs):
        c[k] = dist[i, j]
    lb, ub = np.zeros(nv), np.ones(nv)
    for u, i in enumerate(range(1, n)):
        lb[na + u], ub[na + u] = float(dem[i]), float(cap)
    rows, cols, vals, lhs, rhs, r = [], [], [], [], [], 0
    for i in range(1, n):
        for j in range(n):
            if j != i:
                rows.append(r); cols.append(ai[(i, j)]); vals.append(1.0)
        lhs.append(1.0); rhs.append(1.0); r += 1
        for j in range(n):
            if j != i:
                rows.append(r); cols.append(ai[(j, i)]); vals.append(1.0)
        lhs.append(1.0); rhs.append(1.0); r += 1
    for j in range(1, n):
        rows.append(r); cols.append(ai[(0, j)]); vals.append(1.0)
        rows.append(r); cols.append(ai[(j, 0)]); vals.append(-1.0)
    lhs.append(0.0); rhs.append(0.0); r += 1
    for j in range(1, n):
        rows.append(r); cols.append(ai[(0, j)]); vals.append(1.0)
    lhs.append(float(math.ceil(int(dem.sum()) / cap))); rhs.append(float(n - 1)); r += 1
    for i in range(1, n):
        for j in range(1, n):
            if i != j:
                rows.append(r); cols.append(na + i - 1); vals.append(1.0)
                rows.append(r); cols.append(na + j - 1); vals.append(-1.0)
                rows.append(r); cols.append(ai[(i, j)]); vals.append(float(cap))
                lhs.append(-np.inf); rhs.append(float(cap - dem[j])); r += 1
    res = milp(c=c, integrality=np.zeros(nv, dtype=int), bounds=Bounds(lb, ub),
               constraints=LinearConstraint(csc_matrix((vals, (rows, cols)), shape=(r, nv)), lhs, rhs))
    assert res.status == 0, res.message
    return float(res.fun)


def solve_scf(dist: np.ndarray, dem: np.ndarray, cap: int, k_max: int | None = None, lp_only: bool = False) -> float:
    n = len(dem); arcs = [(i, j) for i in range(n) for j in range(n) if i != j]
    ai = {a: k for k, a in enumerate(arcs)}; na = len(arcs); nv = 2 * na
    c = np.zeros(nv)
    for k, (i, j) in enumerate(arcs):
        c[k] = dist[i, j]
    integ = np.zeros(nv, dtype=int)
    if not lp_only:
        integ[:na] = 1
    lb, ub = np.zeros(nv), np.concatenate([np.ones(na), np.full(na, float(cap))])
    rows, cols, vals, lhs, rhs, r = [], [], [], [], [], 0
    for i in range(1, n):
        for j in range(n):
            if j != i:
                rows.append(r); cols.append(ai[(i, j)]); vals.append(1.0)
        lhs.append(1.0); rhs.append(1.0); r += 1
        for j in range(n):
            if j != i:
                rows.append(r); cols.append(ai[(j, i)]); vals.append(1.0)
        lhs.append(1.0); rhs.append(1.0); r += 1
        for j in range(n):
            if j != i:
                rows.append(r); cols.append(na + ai[(j, i)]); vals.append(1.0)
                rows.append(r); cols.append(na + ai[(i, j)]); vals.append(-1.0)
        lhs.append(float(dem[i])); rhs.append(float(dem[i])); r += 1
    for j in range(1, n):
        rows.append(r); cols.append(ai[(0, j)]); vals.append(1.0)
        rows.append(r); cols.append(ai[(j, 0)]); vals.append(-1.0)
    lhs.append(0.0); rhs.append(0.0); r += 1
    for j in range(1, n):
        rows.append(r); cols.append(ai[(0, j)]); vals.append(1.0)
    lhs.append(float(math.ceil(int(dem.sum()) / cap)))
    rhs.append(float(k_max if k_max is not None else n - 1)); r += 1
    for k, (i, j) in enumerate(arcs):
        rows.append(r); cols.append(na + k); vals.append(1.0)
        rows.append(r); cols.append(k); vals.append(-float(cap - dem[i]))
        lhs.append(-np.inf); rhs.append(0.0); r += 1
        if j != 0:
            rows.append(r); cols.append(na + k); vals.append(1.0)
            rows.append(r); cols.append(k); vals.append(-float(dem[j]))
            lhs.append(0.0); rhs.append(np.inf); r += 1
        else:
            ub[na + k] = 0.0
    res = milp(c=c, integrality=integ, bounds=Bounds(lb, ub),
               constraints=LinearConstraint(csc_matrix((vals, (rows, cols)), shape=(r, nv)), lhs, rhs),
               options={"time_limit": 20.0, "mip_rel_gap": 1e-9})
    assert res.status == 0, res.message
    return float(res.fun)


def main() -> None:
    for n_c in (8, 10, 12, 14, 15, 16):
        _, dem, dist = make_cvrp(n_c, 12, SEED + n_c)
        lpm = solve_mtz_lp(dist, dem, 12)
        lps = solve_scf(dist, dem, 12, lp_only=True)
        opt = solve_scf(dist, dem, 12, lp_only=False)
        print(f"CH1 N={n_c} opt={opt:.2f} MTZ_LP={lpm:.2f} gap_MTZ={(1-lpm/opt)*100:.1f}% SCF_LP={lps:.2f} gap_SCF={(1-lps/opt)*100:.1f}%")

    for n_c in (8, 10, 12, 14, 15, 16, 25, 40):
        _, dem, dist = make_cvrp(n_c, 12, SEED + n_c)
        nn = total_cost(nearest_neighbor(dist, dem, 12), dist)
        cw = clarke_wright(dist, dem, 12)
        c_cw = total_cost(cw, dist)
        c_ls = total_cost(relocate_and_swap(cw, dist, dem, 12), dist)
        print(f"CH2 N={n_c} NN={nn:.2f} CW={c_cw:.2f} CW_LS={c_ls:.2f}")

    rng = np.random.default_rng(SEED + 300)
    coords = np.zeros((21, 2)); coords[1:] = rng.uniform(-40.0, 40.0, size=(20, 2))
    dem20 = np.zeros(21, dtype=int); dem20[1:] = rng.integers(3, 8, size=20)
    d_euc = np.hypot(coords[:, None, 0] - coords[None, :, 0], coords[:, None, 1] - coords[None, :, 1])
    d_asym = d_euc * rng.uniform(0.7, 1.9, size=d_euc.shape)
    d_asym *= np.where(coords[:, None, 0] < coords[None, :, 0], 1.45, 0.80)
    np.fill_diagonal(d_asym, 0.0)
    for label, init in (("NN", nearest_neighbor(d_asym, dem20, 40)), ("CW", clarke_wright(d_asym, dem20, 40))):
        c0 = total_cost(init, d_asym)
        cn = total_cost([two_opt_route(r, d_asym, aware=False)[0] for r in init], d_asym)
        ca = total_cost([two_opt_route(r, d_asym, aware=True)[0] for r in init], d_asym)
        print(f"CH3 {label}: init={c0:.2f} naive={cn:.2f} aware={ca:.2f}")

    dem_bp = np.array([0, 6, 6, 6, 4, 4, 4, 4, 4], dtype=int)
    coords_bp = np.array([[0, 0], [25, 0], [-25, 0], [0, 25], [20, -25], [21, -25], [-20, -25], [-21, -25], [0, -26]], dtype=float)
    dist_bp = np.hypot(coords_bp[:, None, 0] - coords_bp[None, :, 0], coords_bp[:, None, 1] - coords_bp[None, :, 1])
    r_nn_bp, r_cw_bp = nearest_neighbor(dist_bp, dem_bp, 10), clarke_wright(dist_bp, dem_bp, 10)
    opt_k4 = solve_scf(dist_bp, dem_bp, 10, k_max=4)
    opt_free = solve_scf(dist_bp, dem_bp, 10, k_max=None)
    print(f"CH4 NN_K={len(r_nn_bp)} NN_cost={total_cost(r_nn_bp, dist_bp):.2f} CW_K={len(r_cw_bp)} CW_cost={total_cost(r_cw_bp, dist_bp):.2f} SCF_K4={opt_k4:.2f} SCF_free={opt_free:.2f}")


if __name__ == "__main__":
    main()
```

## References

- G. B. Dantzig & J. H. Ramser (1959), [*The Truck Dispatching Problem*](https://doi.org/10.1287/mnsc.6.1.80), Management Science, 6(1), 80–91.
- C. E. Miller, A. W. Tucker & R. A. Zemlin (1960), [*Integer Programming Formulation of Traveling Salesman Problems*](https://doi.org/10.1145/321043.321046), Journal of the ACM, 7(4), 326–329.
- G. Clarke & J. W. Wright (1964), [*Scheduling of Vehicles from a Central Depot to a Number of Delivery Points*](https://doi.org/10.1287/opre.12.4.568), Operations Research, 12(4), 568–581.
- B. Gavish & S. C. Graves (1978), *The Travelling Salesman Problem and Related Problems*, Operations Research Center Working Paper OR-078-78, MIT.
- G. Laporte (1992), [*The vehicle routing problem: An overview of exact and approximate algorithms*](https://doi.org/10.1016/0377-2217(92)90192-C), European Journal of Operational Research, 59(3), 345–358.
- Q. Huangfu & J. A. J. Hall (2018), [*Parallelizing the dual revised simplex method*](https://doi.org/10.1007/s12532-017-0130-5), Mathematical Programming Computation, 10(1), 119–142.
- Related Railroad Science posts on this blog: [RTSP GOP clock drift](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/), [event-F1 vs. Specificity](https://youngunghan.github.io/scitechblog/posts/event-f1-blind-spot-cctv-specificity/), and [MAPE vs. asymmetric inventory cost](https://youngunghan.github.io/scitechblog/posts/mape-vs-asymmetric-inventory-cost/).
