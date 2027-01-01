---
title: "Held-Out in Name Only: Two Leaks and a Confound in My Detector's Evaluation"
date: 2026-06-14 00:00:00 +0900
categories: [AI, Computer Vision]
tags: [object-detection, rtmdet, data-leakage, reproducibility, mlops]
description: "My safety-gear detector reported 0.91 mAP and a −93% drop in false positives. Then I audited my own evaluation and found three validity problems — two data leaks and a confound of seed and training length — that make both numbers softer than they sound. Here's the one I'd trust most."
author: seoultech
image:
  path: assets/img/posts/eval-leakage/cover.webp
  alt: "Reported vs honest: what the evaluation self-audit changed"
mermaid: true
pin: true
cite: true
---

## Introduction

In an [earlier post]({{ '/posts/rtmdet-safety-gear-false-positives/' | relative_url }}) I reported some strong numbers for a construction-site safety-gear detector: **0.91 mean Average Precision (mAP)** on the held-out validation set, and up to **−93%** fewer false positives (on an in-domain probe) after adding empty-ground-truth (empty-GT) negatives. Good numbers — so I went back and tried to *break* them before trusting them.

I found three problems in my own evaluation, and none is a code bug. This post is the honest correction: what each one is, what it affects, and **which number actually survives scrutiny** — the external **−66%**, the only one whose probe shares nothing with training, and even there only the direction is supported.

> **Update (2026-12).** The third problem used to name only the seed, but the compared models also differed in training length (12 and 10 epochs), so the size of the −66% cannot be credited to the negatives alone. COCO's headline Average Precision (AP) is computed over all object sizes at once, not averaged over size buckets. The post also presented memorization, the cause of the external false positives and a lower clip-disjoint score as established; none was measured.
{: .prompt-info }

## The Short Version

**Two of the three problems are data leakage** — the setup quietly let the model be measured on data too close to what it trained on — **and the third is a confound in the comparison itself**: the two models differed in seed and in training length, not only in the negatives.

| Reported number | Taken at face value | Verdict | How to cite it |
|-----------------|--------------------|---------|----------------|
| val mAP **0.908 / 0.911** | held-out generalization | 🔴 **near-train** (Leak 1) | say "AIHub official in-clip split" |
| in-domain false-positive (FP) **−93%** (314→22) | FP suppression | 🔴 probe overlaps training (Leak 2) | call it a "training-overlap" number |
| external FP **−66%** (61→21) | out-of-domain generalization | ✅ training-disjoint; also where the failure was first seen | **cleanest here** (6 frames); size confounded (Confound 3) |
| +neg mAP **+0.003** | accuracy gain | 🟠 seed and training length differ (Confound 3) | read as "no measured loss" only |

## Challenge 1: The "Held-Out" Validation Set Shares Clips With Training (Leak 1)

AIHub 507 ships an official Training/Validation split, and I used Validation as a held-out test set "never seen in training." That is true **per frame** — and false **per clip**.

The split doesn't separate *clips*; it **interleaves frames within the same clip**. In the source archive, a single fixed-camera clip's frames are dealt out alternately: `_0001`/`_0003` to train, `_0002`/`_0004` to val.

```mermaid
flowchart LR
    A["_0001"] --> B["_0002"] --> C["_0003"] --> D["_0004"]
    A --> TR["train split"]
    C --> TR
    B --> VL["val split"]
    D --> VL
```
_Within one clip, frames alternate between the train and val splits — so most val frames sit between two of their own clip's training frames (quantified just below)._

Re-measuring the actual JSON files (train 56,150 / val 6,984):

| Measure | Value |
|---------|------:|
| Distinct clips | 55 in train **and** the same 55 in val (0 val-only clips) |
| val frames within ±1 label-index of a train frame | **94.2%** (6,579) |
| val frames within ±2 | 99.1% |

One honest caveat in the *other* direction: that "±1" is the **label-file index**, not a 33 ms video frame. Labels are sparsely sampled, so adjacent indices can be seconds apart, not milliseconds (in the one clip I checked, the median Δ at index-distance 1 was ~4.8 s). So it isn't literally the same frame twice — but it *is* the same fixed camera, same worker, same violation scene, a few seconds apart. Distributionally that's near-identical.

**So `0.908 / 0.911 mAP` is near-train accuracy; it does not establish generalization to new clips.** It also could not show the false positives that appeared on external footage (YouTube) and on a different site (`New_Sample`): every frame of this validation set contains a violation, so it has no compliant-only frame on which a false alarm could appear. The clip overlap is a property of AIHub's official split, not a bug in my extraction; the violation-only filter was my choice.

**Lesson:** Split by the unit that leaks, not the unit you have. Frames from one clip aren't independent; split by clip/patient/scene (group split), not by row.

## Challenge 2: The False-Positive Probe Overlaps the Training Negatives (Leak 2)

The −93% came from a 50-frame in-domain probe of compliant workers: how many false boxes the baseline vs the negative model emit. The catch: those probe frames overlap the empty-GT **negatives I trained on**. Comparing by file hash:

| Comparison | Overlap |
|------------|---------|
| A/B run — model B's 2,250 negatives vs the 50-frame probe | **26/50 byte-identical** (model A: 0) |
| Full-scale — 26,855 negatives vs the 50-frame probe | **8/50 byte-identical, and 50/50 within ≤6 frames** of a training negative |

The −93% is the full-scale RTMDet-m run, whose negatives overlap that probe directly (the full-scale row above). For the smaller RTMDet-tiny A/B, **−55%**, even more probe frames are byte-identical (26 of 50). Both in-domain comparisons are therefore vulnerable to **memorization**, whose contribution I did not measure, and neither estimates out-of-domain behavior. The number that training data *doesn't* touch is the **external YouTube probe — −66% (61→21 boxes)**: it shares nothing with training, though it is also the set where the failure was first seen. That's the cleanest number in this audit — but, as noted under Limitations, it's a tiny 6-frame probe, and its size is confounded too (Confound 3), so read it as directional.

The 0.3 score threshold is the visualizer's default, an **uncalibrated operating point** — so differences in each model's score distribution leak into the raw FP count.

**The fix:** hold out negative *clips* (not frames) for the probe, and use a few hundred frames. And since a compliant-only probe has no positives, you can't read recall off it — fix the score threshold on a *separate* clip-disjoint set that **does** contain real violations (or report a free-response receiver operating characteristic (FROC) curve — false positives per image vs. recall — over that mixed set), then count this probe's false positives at that fixed operating point, instead of an arbitrary 0.3.

> A subtler version of the same leak: the `val_neg.json` I used for a "penalty-included" mAP draws its 13,357 negative frames from the same 303 clips as the training negatives (median frame distance 2). So that cross-check isn't independent either — it may include memorization.
{: .prompt-info }

**Lesson:** Keep evaluation probes disjoint from training — check by file hash, not by filename or folder. Report an operating point or a curve, not a single uncalibrated threshold.

## Challenge 3: Seed and Training Length Were Not Held Fixed (Confound 3)

Unlike the first two, this one isn't *data* leakage — it's an experimental confound — but it inflated my confidence in the comparison just the same.

MMDetection 3.3.0's `tools/train.py` has no seed flag, and I never set `randomness` in the config — so every run drew a **random seed**. The seeds that actually ran:

| Run | Seed |
|-----|------|
| baseline-m | 66114966 |
| neg-m | 142584584 |
| A/B exp_A / exp_B | 1626408629 / 1429965293 |

Training length differed too: the [earlier post]({{ '/posts/rtmdet-safety-gear-false-positives/' | relative_url }}) lists the baseline as a 12-epoch run and the negatives model as a 10-epoch run.

Three consequences:

- My "controlled" A/B (negatives on vs off) used the same schedule but **differed in seed**, so it wasn't a clean controlled experiment.
- The full-scale comparison differed in **seed and training length** as well as in the negatives.
- A mAP delta of **±0.003** (0.908 → 0.911) is within what I'd treat as plausible run-to-run variance, and the two runs also trained for different lengths. The right reading is **"the model with negatives showed no measured loss,"** *not* "+0.003 improvement."

The headline differences in false positives are not small, and the **direction** is the same in every comparison I have. The earlier post also lists the negatives model at epochs 2, 6, 8 and 10: 10, 56, 26 and 21 false-positive boxes on the external probe, against 61 for the baseline, so it was lower at all four checkpoints. In the RTMDet-tiny A/B, with the same schedule for both models, the model with negatives had 55% fewer boxes (on the probe that overlaps training). The **size** is another matter: the count moves with the epoch, and there is no such series for the baseline, so I cannot credit the full-scale **−66%** (or −93%) to the negatives alone.

**The fix:** train both models with the same schedule and the same seed before comparing them. `--cfg-options randomness.seed=0 randomness.deterministic=True` sets the seed (the `deterministic` flag costs some speed).

**Lesson:** Give both runs the same seed and schedule before reading a difference, and separate **"no loss"** from **"improvement."**

## Results: What the Honest Numbers Are

### The Headline mAP Is a Flattering Average

Even setting leakage aside, the single "0.908 mAP" macro-averages two box granularities of the *same* violation: a small part box (`WO`, e.g. the bare head) and a large whole-worker box (`UA`). The easy whole-worker classes (AP ~0.93–0.94) pull the average up; the harder part boxes sit at 0.875 / 0.880. If you care about localizing the *part*, quote the per-class AP, not the headline.

There's a second decomposition the headline hides: COCO also reports AP restricted to object **size** — AP-small / AP-medium / AP-large (areas below 32², 32²–96², above 96² px). This dataset has *no* COCO-small objects — AP-small comes back as `-1` (undefined). The headline is computed over all sizes at once; the hook and whole-worker boxes (three of the four classes) are mostly large, and it lies close to AP-large (0.909). **AP-medium reads 0.438**, but that number needs care. It averages over the classes that have boxes in this size range, so a class with two boxes counts as much as any other. The hooks are not the issue here: the bucket is dominated by the bare-head part box (`helmet_off_head`), which shrinks to ~21 px at the 640×640 input, plus a two-sample `helmet_off_person` outlier at 0.0. If those are the only two classes in it, 0.438 is half of about 0.876: bare heads score there about as well as they do overall (0.875), and the low value comes from two boxes, not from a weak size range.

### The Numbers to Quote

- **Detection accuracy:** "0.908 / 0.911 mAP on AIHub's official **in-clip** validation split" — near-train; a clip-disjoint score could be lower and has not been measured.
- **False positives, out-of-domain:** **−66%** — the cleanest, training-disjoint probe (but only 6 frames, and a size that also carries the seed and training-length differences) — *not* the in-domain −93%, whose probe overlaps training.
- **Detection with negatives:** "no measured loss" (the +0.003 is not a gain I can credit to the negatives).
- **A/B direction:** supported — fewer false positives with negatives — but the magnitude is directional, not a calibrated rate.

This post does not include the scripts behind its counts (clips, file hashes, false-positive boxes). The Setup callout of the [earlier post]({{ '/posts/rtmdet-safety-gear-false-positives/' | relative_url }}) names the GPU on which the detector was fine-tuned.

Lead with the cleanest number: when two estimates disagree, the cleaner one (here, external −66%, with its 6-frame and seed/training-length caveats) is the honest headline, and the rosier one needs an asterisk.

Re-labeling each number honestly (near-train mAP, external −66% as a direction, "no measured loss") costs nothing and is the difference between a result you can stand behind and one that quietly oversells.

> These lessons aren't detection-specific. The same disease — a single scalar resting on an unstated pipeline assumption — shows up in generative metrics too: a [misconfigured FID]({% post_url 2026-06-18-troubleshooting-fid-wrong-feature-space %}) read 0.24, while one canonical-extractor N=510 draw for the same original model was ~205. That biased finite-sample estimate is diagnostic, not the uniquely "real" FID. The cross-domain pattern, and how to report a metric so it survives scrutiny, is the [capstone]({% post_url 2026-06-22-numbers-eat-pipelines %}).
{: .prompt-info }

## What Didn't Work / Limitations

- **The fix for Leak 1 that I didn't do (yet):** a **clip-disjoint group split** — partition by clip ID (`raw_data_ID`), e.g. 45 train / 10 val clips, stratified by scenario, so no clip spans both sides. I expect a score below 0.91 mAP, but I have not measured it.
- The probes are also statistically thin: the 50 in-domain frames come from effectively **2 clips**, and the 6 external frames from **1 video**.
- I also didn't measure how much the false-positive count varies across seeds.

## Conclusion

The runs with negatives consistently showed fewer false positives — but my first numbers were softer than they read.

1. The detector's "held-out" set wasn't clip-held-out, so 0.908 / 0.911 mAP is near-train and does not establish generalization to new clips.
2. The false-positive probe overlapped training, so the in-domain −93% is a training-overlap number, and the external −66% from 6 frames is the cleaner one.
3. The compared models differed in seed and training length, so read the +0.003 mAP as "no measured loss" and the −66% as a direction.

The most useful thing I did for this project was try to break my own evaluation.

## Resources

- Companion post: [the detector and the empty-GT negatives these numbers came from]({{ '/posts/rtmdet-safety-gear-false-positives/' | relative_url }})
- Background: clip/group-disjoint splitting — scikit-learn [`GroupKFold`](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html) and [`StratifiedGroupKFold`](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.StratifiedGroupKFold.html) — and Kaufman et al., *Leakage in Data Mining* (ACM TKDD, 2012) for the general failure mode — [ACM](https://dl.acm.org/doi/10.1145/2382577.2382579) · [Semantic Scholar](https://www.semanticscholar.org/paper/Leakage-in-data-mining:-formulation,-detection,-and-Kaufman-Rosset/381de4becac0910d1a74c905a3d579dda3571dbd)
