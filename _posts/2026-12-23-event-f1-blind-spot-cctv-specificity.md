---
title: "Why F1 = 90% on Event-Only Clips Still Fails in Rail CCTV — and What Specificity Changes"
date: 2026-12-23 21:00:00 +0900
categories: [AI, Railroad Science]
tags: [model-evaluation, rail-safety, object-detection, reproducibility, math]
description: "Event-only F1 contains no true-negative term, so a detector that passes 90% F1 can still flood rail control rooms with false alarms. Using a deterministic synthetic benchmark, this audit shows how normal-scenario Specificity, counting units, exact rational error budgets, and maximum bipartite matching change pass/fail verdicts."
author: seoultech
image:
  path: assets/img/posts/event-f1-blind-spot-cctv-specificity/cover.webp
  alt: "Horizontal bar comparison at threshold tau = 0.55 on a synthetic rail-CCTV corpus: positive-only F1 passes at 90.7% (98.7% with a first_only clip cap) and 10 s window Specificity hits 98.1%, while 120 s clip Specificity fails at 79.0% and pooled F1 falls to 71.6%"
math: true
mermaid: true
cite: true
---

## Introduction

In rail station and trackside video analytics, almost every minute of live camera footage is uneventful. Yet legacy intelligent-CCTV certification regimes scored systems primarily with event-level **F1** computed on event-bearing clips. Because F1 has no true-negative ($TN$) term, a model can clear a **90% F1** gate while still triggering frequent false alarms during quiet hours.

South Korea's KISA recognized this exact gap in its **2026 intelligent-CCTV performance test reform** (public notices dated September 7 and October 19, 2026). The legacy regime closes on December 30, 2026, while the new regime — running in parallel since September 10, 2026, and retaining both urban rail and high-speed/general rail among its safety domains — adds normal-scenario footage and requires **Specificity $\ge$ 90%** alongside **F1 $\ge$ 90%**, citing ISO/IEC TS 4213:2022 (§§ 3.2.8 and 3.2.11).

This post audits four mathematical and engineering failure modes that decide whether an event-detection system actually passes once quiet hours enter the denominator:

1. **The event-only F1 blind spot** — plus how `first_only` clip capping inflates positive-only F1 and how the Specificity counting unit ($10\,\text{s}$ window vs. $120\,\text{s}$ clip) flips verdicts.
2. **Exact rational error budgets, double penalties, and IEEE-754 drift** at the exact `F1 = 90` boundary.
3. **Greedy vs. optimal temporal matching** under dense alarms and variable-width tolerance windows.
4. **What to report** alongside every event-detection F1 and Specificity score.

> **Setup.** Every number, clip, and alarm in this post comes from a 100% synthetic, deterministic benchmark — zero proprietary footage, private logs, or external dependencies. Corpus: **40 positive** `120 s` clips (1 true intrusion event each, matching window $[-2\,\text{s}, +10\,\text{s}]$) and **100 normal/hard-negative** `120 s` clips ($12 \times 10\,\text{s}$ windows each, `3.33` camera-hours total), cooldown `15 s`, Python 3.13.9 stdlib only (`fractions`, `math`, `random`), seed `20261223`. Figures generated with NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0 (`tools/figures/event_f1_specificity.py`). Complete runnable script in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: Why Event-Only F1 Cannot See False Alarms on Quiet Hours

ISO/IEC TS 4213:2022 writes the two gate metrics as:

$$
\text{F1} = \frac{2\,TP}{2\,TP + FP + FN} \qquad (\text{§ 3.2.8}),
\qquad
\text{Specificity} = \frac{TN}{TN + FP} \qquad (\text{§ 3.2.11}).
$$

Look at the numerator and denominator of F1: **$TN$ never appears.** In an event-only benchmark, every hour of uneventful trackside video where a detector stays silent contributes zero credit — and, worse, any false-alarm behavior that lives primarily on *normal* footage (passing-train glare, headlight reflections, drifting shadows, maintenance silhouettes) never enters `FP`.

```mermaid
flowchart LR
    A["Trackside CCTV stream"] --> B{"Scored corpus"}
    B -->|"Event-only clips (no TN)"| C["F1 ignores quiet-hour FPs"]
    C --> D["Low tau passes F1 >= 90%"]
    B -->|"Event + normal clips"| E["Specificity = TN / (TN + FP)"]
    E --> F{"Counting unit?"}
    F -->|"10 s window (K = 12)"| G["98.1% (illusion of safety)"]
    F -->|"120 s whole clip"| H["79.0% FAIL (21/100 clips fire)"]
```

### Synthetic Threshold Sweep: The F1-Only Trap

In the synthetic generator, every second receives a score in $[0, 1]$: quiet background noise ($\mathcal{N}(0.14, 0.08)$ clamped to $[0, 1]$), true intrusion peaks placed at $\operatorname{round}(g) + \Delta$ with integer $\Delta \in \{0, 1, 2, 3, 4\}\,\text{s}$ (so within $[g - 0.5\,\text{s}, g + 4.5\,\text{s}]$, strictly inside the $[-2\,\text{s}, +10\,\text{s}]$ matching window; 35% of positive clips also carry a lingering post-event score `16–22 s` after the peak), and 0–2 hard-negative nuisance bursts per normal clip.

Sweeping threshold $\tau$ with a `15 s` cooldown (`first_only = False`) versus a clip-capped anti-pattern (`first_only = True` on positive clips, stopping after the first emitted alarm) produces three sharply different regimes:

| $\tau$ | `TP / FP+ / FN` (cooldown) | Pos-Only F1 (cooldown) | Pos-Only F1 (`first_only`) | Clip Spec. (`120 s`) | Window Spec. (`10 s`) | Pooled F1 (incl. normal FPs) | Normal `FA / cam-hr` |
|---:|:---:|---:|---:|---:|---:|---:|---:|
| `0.35` | `40 / 25 / 0` | `76.19%` | `82.50%` | `30.00%` (70 FP clips) | `92.42%` | `40.82%` | `27.30` |
| `0.45` | `40 / 14 / 0` | `85.11%` | **`100.00%`** | **`61.00%`** (39 FP clips) | `96.42%` | `58.39%` | `12.90` |
| **`0.55`** | `39 / 7 / 1` | **`90.70%`** | **`98.73%`** | **`79.00%`** (21 FP clips) | **`98.08%`** | `71.56%` | **`6.90`** |
| `0.60` | `38 / 2 / 2` | `95.00%` | `97.44%` | `95.00%` (5 FP clips) | `99.58%` | `89.41%` | `1.50` |
| **`0.65`** | `37 / 0 / 3` | **`96.10%`** | `96.10%` | **`99.00%`** (1 FP clip) | `99.92%` | **`94.87%`** | `0.30` |
| `0.70` | `33 / 0 / 7` | `90.41%` | `90.41%` | `99.00%` (1 FP clip) | `99.92%` | `89.19%` | `0.30` |
| `0.75` | `27 / 0 / 13` | `80.60%` | `80.60%` | `100.00%` (0 FP clips) | `100.00%` | `80.60%` | `0.00` |
| `0.85` | `13 / 0 / 27` | `49.06%` | `49.06%` | `100.00%` (0 FP clips) | `100.00%` | `49.06%` | `0.00` |

Three traps stand out immediately:

1. **Passing positive-only F1 still fails normal footage.** At $\tau = 0.55$, cooldown-gated positive-only F1 clears the gate (`90.70%`), yet **21 of 100 normal clips** emit a false alarm (`79.00%` clip Specificity, `6.90` false alarms per camera-hour). Only raising $\tau$ into the **`0.60–0.70` dual-pass band** (peaking at $\tau = 0.65$: `96.10%` F1, `99.00%` clip Specificity, `0.30 FA / cam-hr`) clears both gates at once; pushing to $\tau = 0.75$ hits `100.00%` Specificity while collapsing F1 to `80.60%`.
2. **Clip-capping (`first_only = True`) hides re-triggers.** Assuming "one clip contains one event, stop after the first alarm" produces a **perfect `100.00%` (`40/0/0`)** positive-only F1 at $\tau = 0.45$ — when real cooldown logic actually emits 14 post-event false alarms (`85.11%`) and normal footage fails at **`61.00%`** Specificity (`12.90 FA / cam-hr`). Worse, on a continuous live stream with two separate intrusions in one clip, `first_only` silently drops the second event.
3. **The counting-unit illusion: $\text{Spec}_{\text{clip}} = (1 - p)^K$.** If a normal clip contains $K$ independent $10\,\text{s}$ windows and each window has false-alarm probability $p = 1\%$ (**`99%` window Specificity**), the chance that the *entire* clip stays silent shrinks exponentially with duration:

$$
\text{Spec}_{\text{clip}}(K) = (1 - p)^K.
$$

| Normal clip duration | Windows ($K$, `10 s` each) | Whole-clip Specificity at $p = 1\%$ |
|---:|---:|---:|
| `30 s` | `3` | `97.03%` |
| `120 s` | `12` | **`88.64%`** (fails `90%`) |
| `300 s` | `30` | `73.97%` |
| `600 s` | `60` | **`54.72%`** |

That explains why `tau = 0.55` prints **`98.08%`** per-10s-window Specificity while failing clip-level Specificity at **`79.00%`**. Any published Specificity percentage without its denominator unit (`frame`, `10 s window`, `clip`, or `FA / camera-hour`) is non-comparable.

![Two-panel figure showing the threshold sweep across F1 and Specificity metrics on the left and the exponential collapse of whole-clip Specificity (1-p)^K across clip durations on the right](/assets/img/posts/event-f1-blind-spot-cctv-specificity/f1-specificity-tradeoff.webp)
_Panel A: Threshold sweep on the synthetic corpus (`seed = 20261223`). Red band marks the F1-only trap (`tau = 0.55`); green band marks the dual-pass region (`tau = 0.60–0.70`). Panel B: Whole-clip Specificity $(1 - p)^K$ when per-`10 s`-window false-alarm probability is $p$; at $p = 1\%$ (`99%` window Specificity), `120 s` clips fall below `90%` (`88.6%`) and `600 s` clips fall to `54.7%`._

**Lesson:** Pair event F1 with normal-scenario Specificity on the *same* un-capped alarm emitter, and always state the counting unit and `FA / camera-hour`.

## Challenge 2: Exact Rational Error Budgets, Double Penalties, and Float Boundary Drift

Expressing the `90%` F1 gate algebraically reveals a tight integer budget. For $TP > 0$, $\text{F1} = \frac{200\,TP}{2\,TP + FP + FN} \ge 90$:

$$
200\,TP \ge 90\,(2\,TP + FP + FN)
\iff
2\,TP \ge 9\,(FP + FN)
\iff
FP + FN \le \left\lfloor \frac{2\,TP}{9} \right\rfloor.
$$

Two practical consequences follow immediately:

1. **Out-of-window policy flips verdicts on identical alarms.** When a detector fires slightly outside the matching window around a true event, strict scoring (`fp_and_fn`) counts **both** one `FP` (bad alarm) and one `FN` (unmatched ground truth) — burning **2 units** of error budget per late alarm. Lenient attribution (`fp_only`, excusing the `FN` if an alarm fell within a wider attribution radius) burns only **1 unit**. On the exact same predictions:

| Ground truths | On-time (`TP`) | Late (out-of-window) | Strict `fp_and_fn` F1 | Lenient `fp_only` F1 | Budget at fixed `TP` |
|---:|---:|---:|---:|---:|---:|
| `10` | `9` | `1` | `90.00%` (PASS, 0 margin) | `94.74%` (PASS) | `2` |
| **`20`** | **`17`** | **`3`** | **`85.00%` (FAIL)** | **`91.89%` (PASS)** | `3` |

   A single policy toggle turns a **`85.00%` FAIL** into a **`91.89%` PASS** — a `+6.89`-point swing with zero change to the detector.

2. **IEEE-754 floats silently fail exact `90.0%` gates.** Computing F1 via intermediate precision and recall floats ($2pr/(p+r) \times 100$) loses rounding accuracy on exact boundary triples. At **`TP = 27, FP = 1, FN = 5`**:
   - Exact arithmetic (`fractions.Fraction(200 * 27, 54 + 1 + 5)`): **`90`** (`PASS`).
   - Binary64 `2 * p * r / (p + r) * 100`: **`89.99999999999999 < 90.0`** (`FAIL`).

   Across $1 \le TP \le 199$, **86 exact-90 triples** silently flip below `90.0` under `2 * p * r / (p + r) * 100`. Scoring gates should use `fractions.Fraction` (or integer cross-multiplication `tp > 0 and 2 * tp >= 9 * (fp + fn)`), never unguarded float comparisons.

**Lesson:** Lock the out-of-window policy (`fp_and_fn` vs. `fp_only`) before tuning, and evaluate pass/fail thresholds with exact rational or integer arithmetic.

## Challenge 3: Why Greedy Event Matching Breaks Under Dense Alarms

When multiple events occur close together (e.g., busy platform bursts or tight tolerances), *how* you pair alarms with ground-truth windows changes `TP`, `FP`, and `FN` even after the alarms are frozen.

- **Minimal counterexample 1 — nearest-first greedy fails on uniform windows.** Take width-`4.0 s` windows `[-2.0, +2.0]` around `GT = [10.0, 12.6]` (`[8.0, 12.0]` and `[10.6, 14.6]`) and alarms `SA = [8.5, 10.7]`. Nearest-first greedy pairs `10.7` with `10.0` (`|0.7| < |1.5|`), stranding `8.5` outside `[10.6, 14.6]` — yielding **`(TP=1, FP=1, FN=1) → F1 = 50.00%`**. Maximum bipartite matching pairs `(10.0, 8.5)` and `(12.6, 10.7)` — **`(TP=2, FP=0, FN=0) → F1 = 100.00%`**.
- **Minimal counterexample 2 — start-time greedy fails on variable-width windows.** Take windows `[8.0, 20.0]` and `[10.0, 12.0]` with alarms `SA = [11.0, 18.0]`. Start-time greedy assigns `11.0` to the earlier-starting wide window `[8.0, 20.0]`, leaving `[10.0, 12.0]` unmatched (**`50.00%`**). Maximum bipartite matching assigns `18.0` to `[8.0, 20.0]` and `11.0` to `[10.0, 12.0]` (**`100.00%`**).
- **Dense 60-event synthetic stream (`seed = 20261224`, uniform `[-2.0, +2.0]` windows, 6 extra false alarms):**

| Matcher | `TP / FP / FN` | Exact F1 | Verdict (`>= 90%`) |
|---|:---:|---:|:---:|
| Nearest-first greedy | `56 / 10 / 4` | **`88.89%`** | **FAIL** |
| Start-time greedy (uniform only) | `60 / 6 / 0` | `95.24%` | PASS |
| **Maximum bipartite (Kuhn, stdlib)** | **`60 / 6 / 0`** | **`95.24%`** | **PASS** |

Nearest-first greedy under-counts 4 true positives and flips the verdict from **`95.24%` PASS** to **`88.89%` FAIL** (`-6.35` points) on the exact same detections. (In external verification, Kuhn's cardinality matches `scipy.optimize.linear_sum_assignment` on the identical cost matrix.) Note that start-time greedy happens to stay optimal only when all windows share the same width; maximum bipartite matching is optimal for *both* uniform and variable-width windows.

**Lesson:** Always match events to ground-truth windows with exact maximum bipartite matching (Kuhn's augmenting path or Hungarian / `linear_sum_assignment`), logging greedy matchers only as diagnostics.

## Challenge 4: What to Report Next to an Event-Detection F1 and Specificity Score

A single pair of percentages (`F1 = 96.1%`, `Spec = 99.0%`) is still uncomparable unless accompanied by six concrete details:

1. **Exact corpus split & duration:** counts and total camera-hours of positive clips and normal/hard-negative clips, noting whether scenes overlap across splits.
2. **Alarm-emission rule:** score threshold $\tau$, cooldown duration, hysteresis/persistence parameters, and explicit confirmation that `first_only` clip capping is **off**.
3. **Specificity counting unit:** frame, fixed window (state width in seconds), whole clip, or `FA / camera-hour` (ideally report both clip Specificity and `FA / cam-hr`).
4. **Matching algorithm & window bounds:** pre/post tolerance per event class, matcher (maximum bipartite vs. greedy), and exact tie-breaking rule.
5. **Out-of-window policy:** `fp_and_fn` (strict double penalty) vs. `fp_only` (lenient attribution radius).
6. **Arithmetic & margin:** exact rational `Fraction` (or integer inequality) result and the remaining error budget $\lfloor 2\,TP / 9 \rfloor - (FP + FN)$.

Compact reporting template:

> Event detection was evaluated with `cooldown = 15 s` (`first_only = off`) on 40 positive (`120 s`, 1 event each) and 100 normal (`120 s`, `3.33` camera-hours) clips using maximum bipartite matching (`[-2 s, +10 s]` window), strict `fp_and_fn` out-of-window accounting, and exact `fractions.Fraction` arithmetic. At `tau = 0.65`, positive-only F1 was `96.10%` (`37/0/3`), normal clip Specificity was `99.00%` (`99/100` silent clips, `0.30 FA / cam-hr`), and pooled F1 was `94.87%`.

## Results

| Audit check | Failure / Naive value | Corrected / Reference value | Gap |
|---|---:|---:|---:|
| Low threshold `tau = 0.55` (`cooldown = 15 s`) | Pos-only F1 `90.70%` (PASS) | Clip Spec. `79.00%` (FAIL, `6.90 FA / hr`) | Quiet hours break verdict |
| Clip capping `first_only` at `tau = 0.45` | `100.00%` (`40/0/0`) | Cooldown `85.11%` (`40/14/0`), Spec. `61.00%` | `+14.89 pts` fake F1 |
| Counting unit at `p = 1%` per `10 s` window | `99.00%` (10 s window) | `88.64%` (`120 s`) / `54.72%` (`600 s`) | Exponential decay $(1-p)^K$ |
| Out-of-window policy (`20 GT`, `17` on-time, `3` late) | `fp_only`: `91.89%` (PASS) | `fp_and_fn`: `85.00%` (FAIL) | `-6.89 pts` verdict flip |
| Exact `90%` float boundary (`TP=27, FP=1, FN=5`) | `89.99999999999999` (FAIL) | `Fraction(90, 1)` (PASS) | `86` failures in `TP ∈ [1, 199]` |
| Dense `60`-event stream (`[-2 s, +2 s]`) | Nearest greedy `88.89%` (FAIL) | Max bipartite `95.24%` (PASS) | `+6.35 pts` verdict flip |

## What Didn't Work / Limitations

- **Synthetic scope:** The corpus models per-second i.i.d. background noise plus discrete hard-negative bursts. Real rail CCTV exhibits strongly correlated temporal bursts (weather, headlights, crowd flow), camera-specific domain shift, and non-stationary drift across day/night cycles, so real-world `Spec_clip` will typically deviate from the exact independence curve $(1 - p)^K$.
- **Public KISA reform details still unspecified in overview slides:** Public September/October 2026 overview notices mandate `F1 >= 90%` and `Specificity >= 90%` on normal-scenario footage, but do **not** publish the exact official Specificity counting unit (clip vs. window), whether `fp_and_fn` or `fp_only` applies to out-of-window alarms, or updated thresholds for IoU-based tasks. Treat those choices as explicit assumptions until published in detailed test specifications.
- **No substitute for stream clock integrity:** Even a perfect evaluator cannot rescue shifted timestamps after an RTSP reconnect — pair evaluation audits with the clock-origin checks covered in [Why RTSP Reconnects Shift Event Timestamps by Whole GOPs](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/).

## Conclusion

1. **Event-only F1 hides quiet-hour failures.** Without normal footage and Specificity on the *same* un-capped alarm emitter, a threshold that passes `90%` F1 can still fire dozens of false alarms per day — and `first_only` clip capping masks post-event re-triggers entirely.
2. **State the counting unit and lock the policy before tuning.** Whole-clip Specificity drops as $(1 - p)^K$, out-of-window `fp_and_fn` vs. `fp_only` can swing verdicts by nearly `7` points, and IEEE-754 precision/recall arithmetic silently rejects `86` exact-`90` triples for $TP \le 199$.
3. **Match events with maximum bipartite matching, not nearest-first greedy.** On dense streams, greedy matching alone turned a `95.24%` pass into an `88.89%` fail.

## Reproduction

Save the script below as `event_f1_specificity_audit.py` and run `python3 event_f1_specificity_audit.py` (Python standard library only, zero external packages):

```python
"""Deterministic stdlib reproduction for the event-F1 & Specificity audit."""

from __future__ import annotations

import math
import random
from fractions import Fraction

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


def f1_exact(tp: int, fp: int, fn: int) -> Fraction:
    if tp < 0 or fp < 0 or fn < 0:
        raise ValueError(f"counts must be non-negative: tp={tp}, fp={fp}, fn={fn}")
    denom = 2 * tp + fp + fn
    return Fraction(0, 1) if denom == 0 else Fraction(200 * tp, denom)


def specificity_exact(tn: int, fp: int) -> Fraction:
    if tn < 0 or fp < 0:
        raise ValueError(f"counts must be non-negative: tn={tn}, fp={fp}")
    denom = tn + fp
    if denom == 0:
        raise ValueError("tn + fp must be positive")
    return Fraction(100 * tn, denom)


def error_budget_at_tp(tp: int, pass_line: Fraction = PASS_LINE) -> int:
    if tp < 0:
        raise ValueError(f"tp must be non-negative, got {tp}")
    if pass_line <= Fraction(0, 1) or pass_line > Fraction(100, 1):
        raise ValueError(f"pass_line must be in (0, 100], got {pass_line}")
    if tp == 0:
        return 0
    limit = (Fraction(200, 1) / pass_line - Fraction(2, 1)) * tp
    return limit.numerator // limit.denominator


def generate_corpus(seed: int = SEED):
    rng = random.Random(seed)
    pos_clips = []
    for _ in range(N_POS):
        gt = rng.uniform(25.0, 82.0)
        scores = [max(0.0, min(1.0, rng.gauss(0.14, 0.08))) for _ in range(CLIP_LEN_S)]
        peak_t = int(round(gt)) + rng.randint(0, 4)
        peak_val = rng.uniform(0.68, 0.94)
        if rng.random() < 0.14:
            peak_val = rng.uniform(0.46, 0.65)
        scores[peak_t] = max(scores[peak_t], peak_val)
        if peak_t + 1 < CLIP_LEN_S:
            scores[peak_t + 1] = max(scores[peak_t + 1], peak_val - rng.uniform(0.03, 0.12))
        if rng.random() < 0.35:
            lt = peak_t + rng.randint(16, 22)
            if lt < CLIP_LEN_S:
                scores[lt] = max(scores[lt], rng.uniform(0.46, 0.62))
        pos_clips.append((gt, scores))

    neg_clips = []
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
        neg_clips.append(scores)
    return pos_clips, neg_clips


def emit_alarms(scores: list[float], tau: float, cooldown_s: float = COOLDOWN_S, first_only: bool = False) -> list[float]:
    if not math.isfinite(tau):
        raise ValueError(f"tau must be finite, got {tau!r}")
    if not math.isfinite(cooldown_s) or cooldown_s < 0.0:
        raise ValueError(f"cooldown_s must be finite and non-negative, got {cooldown_s!r}")
    alarms = []
    last_t = -math.inf
    for t, s in enumerate(scores):
        if s >= tau and (t - last_t) >= cooldown_s:
            alarms.append(float(t))
            last_t = float(t)
            if first_only:
                break
    return alarms


def evaluate_threshold(pos_clips, neg_clips, tau: float, first_only: bool = False):
    tp = fp_pos = fn = 0
    for gt, scores in pos_clips:
        alarms = emit_alarms(scores, tau, first_only=first_only)
        matched = False
        for a in alarms:
            if not matched and (gt - WIN_PRE_S) <= a <= (gt + WIN_POST_S):
                matched = True
            else:
                fp_pos += 1
        if matched:
            tp += 1
        else:
            fn += 1
    neg_fp = tn_clips = fp_clips = tn_wins = fp_wins = 0
    for scores in neg_clips:
        alarms = emit_alarms(scores, tau, first_only=False)
        neg_fp += len(alarms)
        if alarms:
            fp_clips += 1
        else:
            tn_clips += 1
        wins = {min(K_WINS - 1, int(a) // WIN_LEN_S) for a in alarms}
        fp_wins += len(wins)
        tn_wins += K_WINS - len(wins)
    neg_hours = len(neg_clips) * CLIP_LEN_S / 3600.0
    return {
        "tp": tp, "fp_pos": fp_pos, "fn": fn, "neg_fp": neg_fp,
        "fp_clips": fp_clips, "tn_clips": tn_clips, "fp_wins": fp_wins, "tn_wins": tn_wins,
        "pos_f1": f1_exact(tp, fp_pos, fn),
        "clip_spec": specificity_exact(tn_clips, fp_clips),
        "win_spec": specificity_exact(tn_wins, fp_wins),
        "comb_f1": f1_exact(tp, fp_pos + neg_fp, fn),
        "fa_hr": neg_fp / neg_hours,
    }


def match_nearest_greedy(windows: list[tuple[float, float, float]], alarms: list[float]) -> tuple[int, int, int]:
    pairs = []
    for gi, (g, lo, hi) in enumerate(windows):
        for ai, a in enumerate(alarms):
            if lo <= a <= hi:
                pairs.append((abs(a - g), g, a, gi, ai))
    pairs.sort()
    ug, ua = set(), set()
    for _, _, _, gi, ai in pairs:
        if gi not in ug and ai not in ua:
            ug.add(gi)
            ua.add(ai)
    return len(ug), len(alarms) - len(ua), len(windows) - len(ug)


def match_start_greedy(windows: list[tuple[float, float, float]], alarms: list[float]) -> tuple[int, int, int]:
    order = sorted(range(len(windows)), key=lambda i: (windows[i][1], windows[i][2], i))
    sorted_alarms = sorted(range(len(alarms)), key=lambda j: (alarms[j], j))
    used_a = set()
    tp = 0
    for gi in order:
        _, lo, hi = windows[gi]
        for ai in sorted_alarms:
            if ai not in used_a and lo <= alarms[ai] <= hi:
                used_a.add(ai)
                tp += 1
                break
    return tp, len(alarms) - tp, len(windows) - tp


def match_max_bipartite(windows: list[tuple[float, float, float]], alarms: list[float]) -> tuple[int, int, int]:
    adj = [[ai for ai, a in enumerate(alarms) if lo <= a <= hi] for _, lo, hi in windows]
    match_a = [-1] * len(alarms)

    def dfs(u: int, seen: set[int]) -> bool:
        for v in adj[u]:
            if v in seen:
                continue
            seen.add(v)
            if match_a[v] == -1 or dfs(match_a[v], seen):
                match_a[v] = u
                return True
        return False

    tp = sum(1 for u in range(len(windows)) if dfs(u, set()))
    return tp, len(alarms) - tp, len(windows) - tp


def main() -> None:
    pos, neg = generate_corpus(SEED)
    print("SWEEP:")
    for tau in (0.35, 0.45, 0.55, 0.60, 0.65, 0.70, 0.75, 0.85):
        rc = evaluate_threshold(pos, neg, tau, first_only=False)
        rk = evaluate_threshold(pos, neg, tau, first_only=True)
        print(
            f"tau={tau:.2f} | tp/fp/fn={rc['tp']}/{rc['fp_pos']}/{rc['fn']}"
            f" | posF1={float(rc['pos_f1']):.2f}%"
            f" | capF1={float(rk['pos_f1']):.2f}% (fp={rk['fp_pos']},fn={rk['fn']})"
            f" | clipSp={float(rc['clip_spec']):.2f}% ({rc['fp_clips']}fp)"
            f" | winSp={float(rc['win_spec']):.2f}% ({rc['fp_wins']}/{N_NEG*K_WINS})"
            f" | combF1={float(rc['comb_f1']):.2f}%"
            f" | fa_hr={rc['fa_hr']:.2f}"
        )

    print("\nCOUNTING_UNIT (p=0.01 per 10s window):")
    for secs in (30, 120, 300, 600):
        k = secs // WIN_LEN_S
        print(f"dur={secs}s K={k} spec_clip={100.0 * (0.99 ** k):.2f}%")

    print("\nERROR_BUDGET & POLICY_FLIP:")
    for n_gt, on_time, late in ((10, 9, 1), (20, 17, 3)):
        f1_strict = f1_exact(on_time, late, late)
        f1_lenient = f1_exact(on_time, late, 0)
        print(
            f"N_GT={n_gt} on_time={on_time} late={late}"
            f" | fp_and_fn={float(f1_strict):.2f}% | fp_only={float(f1_lenient):.2f}%"
            f" | budget_at_TP={on_time}:{error_budget_at_tp(on_time)}"
        )

    print("\nIEEE754_BOUNDARY:")
    fail_count = 0
    for tp in range(1, 200):
        if (2 * tp) % 9 != 0:
            continue
        err = (2 * tp) // 9
        for fp in range(err + 1):
            fn = err - fp
            p = tp / (tp + fp)
            r = tp / (tp + fn)
            f1_pr = 2.0 * p * r / (p + r) * 100.0
            if f1_exact(tp, fp, fn) == Fraction(90, 1) and f1_pr < 90.0:
                fail_count += 1
    p27, r27 = 27 / 28, 27 / 32
    f1_27 = 2.0 * p27 * r27 / (p27 + r27) * 100.0
    print(f"tp=27 fp=1 fn=5 exact={f1_exact(27,1,5)} float_pr={f1_27!r} fails_tp_1_to_199={fail_count}")

    print("\nMATCHING_COUNTEREXAMPLES:")
    w_uni = [(10.0, 8.0, 12.0), (12.6, 10.6, 14.6)]
    a_uni = [8.5, 10.7]
    print("uniform_nearest_greedy:", match_nearest_greedy(w_uni, a_uni), f"{float(f1_exact(*match_nearest_greedy(w_uni, a_uni))):.2f}%")
    print("uniform_max_bipartite :", match_max_bipartite(w_uni, a_uni), f"{float(f1_exact(*match_max_bipartite(w_uni, a_uni))):.2f}%")

    w_var = [(10.0, 8.0, 20.0), (11.0, 10.0, 12.0)]
    a_var = [11.0, 18.0]
    print("varwidth_start_greedy :", match_start_greedy(w_var, a_var), f"{float(f1_exact(*match_start_greedy(w_var, a_var))):.2f}%")
    print("varwidth_max_bipartite:", match_max_bipartite(w_var, a_var), f"{float(f1_exact(*match_max_bipartite(w_var, a_var))):.2f}%")

    rng = random.Random(SEED + 1)
    gts = []
    t = 0.0
    for _ in range(60):
        t += rng.uniform(1.4, 3.6)
        gts.append(round(t, 2))
    alarms = [round(g + rng.uniform(-1.95, 1.95), 2) for g in gts]
    for _ in range(6):
        alarms.append(round(rng.uniform(0.0, t + 1.0), 2))
    alarms.sort()
    w_dense = [(g, g - 2.0, g + 2.0) for g in gts]
    ng = match_nearest_greedy(w_dense, alarms)
    sg = match_start_greedy(w_dense, alarms)
    mb = match_max_bipartite(w_dense, alarms)
    print(f"dense60 nearest_greedy={ng} ({float(f1_exact(*ng)):.2f}%) start_greedy={sg} ({float(f1_exact(*sg)):.2f}%) max_bipartite={mb} ({float(f1_exact(*mb)):.2f}%)")


if __name__ == "__main__":
    main()
```

## References

- **ISO/IEC TS 4213:2022**, *Information technology — Artificial intelligence — Assessment of machine learning classification performance*, §§ 3.2.8 (F1-score) and 3.2.11 (Specificity).
- **KISA / Ksecurity (September 7, 2026)**, [Intelligent CCTV Performance Test Reform & New System Briefing](https://www.ksecurity.or.kr/user/bbs/kisis/26/95/bbsDataView/36981.do).
- **KISA / Ksecurity (October 19, 2026)**, [Legacy Intelligent CCTV Performance Test Closure Notice](https://www.ksecurity.or.kr/user/bbs/kisis/26/95/bbsDataView/37517.do).
- **H. W. Kuhn (1955)**, *The Hungarian Method for the Assignment Problem*, Naval Research Logistics Quarterly, 2(1–2), 83–97.
- Related audits on this blog: [Why RTSP Reconnects Shift Event Timestamps by Whole GOPs](https://youngunghan.github.io/scitechblog/posts/rtsp-reconnect-gop-clock-drift/) and [Same Two Masks, HD95 of 0 mm in MedPy and 46 mm in MONAI](https://youngunghan.github.io/scitechblog/posts/hd95-medpy-monai/).
