---
title: "Numbers Eat Pipelines: Three Projects, One Habit of Distrusting Your Own Metrics"
date: 2026-06-22 07:00:00 +0900
categories: [AI, Best Practices]
tags: [reproducibility, model-evaluation, fid, negative-results, mlops, diffusion-models]
description: "A detector reported 0.91 near-train mAP, a GAN reported a non-standard FID of 0.24, and a diffusion model's validation loss plateaued at 0.9425 -- the NLL of a two-scalar constant baseline. All three numbers were easy to overinterpret until their pipelines were audited."
author: seoultech
image:
  path: assets/img/posts/numbers-eat-pipelines/cover.webp
  alt: "Three domains, one lesson: a GAN's FID, a detector's mAP, and a diffusion model's validation loss all depend on the pipeline behind the number"
mermaid: true
pin: true
cite: true
---

## Introduction

Three unrelated projects on this blog — a safety-gear **object detector**, a text-to-image **generative adversarial network (GAN)**, and an image **diffusion model** — converged on the same lesson, the hard way. In each, the headline number looked impressive (or, for the diffusion model, looked converged) but did not support the conclusion initially attached to it. The detector's mean Average Precision (mAP) of 0.91 was near-train, the GAN's Fréchet Inception Distance (FID) of 0.24 was on a non-comparable scale, and the diffusion model's validation loss of 0.9425 equaled the negative log-likelihood (NLL) of a two-scalar constant baseline. The fix began with a better *understanding of what the number was made of*.

> **Update (2026-12).** This post called the missing forward posterior the root cause of the diffusion plateau. It is one confirmed defect: the reported post-fix runs with a known size also used a different, much smaller network, so the two effects cannot be separated. The hypothesis sweep had three intervention configurations and one baseline, not four interventions, and the cover now shows all three projects. The detector comparison also differed in training length, not only in the seed.
{: .prompt-info }

## The pattern

- The detector scored **0.91 mAP**. It also fired `helmet_off` on workers wearing helmets.
- The GAN scored **FID 0.24** in a non-standard feature space. A canonical 2048-d re-evaluation on one N=510 draw was **~205**.
- The diffusion model's validation loss plateaued at **0.9425**. That was the analytic NLL of the best constant two-scalar Gaussian — a 329,452,500-parameter network scoring like a two-parameter one.

None of these results was fabricated by the model. All three were **pipeline-dependent measurements presented without enough scope** — and the habit that caught that problem is portable across domains. This post pulls the three threads together and shows how a cheap experiment can reprioritize a hypothesis without pretending to prove its cause.

## Challenge 1: A Non-Comparable Generative Metric

The GAN's evaluation notebook computed FID with a library default that scored in the wrong feature space — 1000-d Inception *logits* instead of the conventional 2048-d `pool3`. The number it produced (0.24) was on a non-comparable scale; a canonical-extractor N=510 draw for the original model was ~205 (the ratio is model-dependent, so the two do not convert). That estimate is useful for same-N internal diagnosis, not a uniquely "real" or literature-comparable FID. The [full diagnosis is here]({% post_url 2026-06-18-troubleshooting-fid-wrong-feature-space %}), and the reusable [reporting protocol here]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %}).

The tell was a mismatch between the tiny number and visibly blurry samples. Published face-GAN ranges were a reason to audit the pipeline, not a direct benchmark because sample count and preprocessing differed. **A number that contradicts every qualitative check needs an audit before celebration.**

**Lesson:** Pin the extractor, the input pipeline and N before comparing one FID with another.

## Challenge 2: A Near-Train Detection Split

The detector's "held-out" validation split wasn't held out the way it looked: AIHub's official split interleaves frames *within the same clip*, so ~94% of validation frames sat within ±1 label-index of a training frame from the same fixed camera. The 0.91 was a **near-train** number. A second probe (false positives) overlapped the training negatives, and the compared models differed in seed and in training length. The [self-audit is here]({% post_url 2026-06-14-detector-evaluation-leakage-self-audit %}).

Same shape as Challenge 1: the scalar could be computed correctly while answering the wrong deployment question. "Fakes from one fixed prompt" (a second FID sampling bug) and "validation frames from training clips" (the mAP split issue) both narrow the evaluated distribution without making that scope obvious.

**Lesson:** Split by the unit that leaks, here the clip, and check probe overlap by file hash.

## Challenge 3: A Converged Loss That Wasn't

A public PyTorch reimplementation of Sohl-Dickstein et al. 2015 (arXiv:1503.03585) had its MNIST validation loss pinned at 0.9424–0.9426 for thousands of batches. A flat loss reads as convergence — until you compute what a trivial baseline costs on the same objective. Normalized to [-1, 1], MNIST test has global mean -0.7350 and std 0.6210; the analytic NLL of the best constant two-scalar Gaussian fit to that data is 0.9425. A 329,452,500-parameter model was matching a two-parameter baseline to within about 0.0001. One confirmed defect: the forward posterior `q(x^(t-1)|x^(t),x^(0))` — the term the paper's entire training objective is built from — appeared nowhere in the image-model code path. It is not shown to be the only cause: the reported post-fix runs with a known size also used a different, much smaller network, so the audit cannot separate the effect of the objective from that of the network. The [full audit is here]({% post_url 2026-07-22-dpm-mnist-audit %}).

Same smell as the other two, with a twist specific to this domain: the samples were visibly noise while the loss looked converged, and nobody caught it by eye because `torchvision`'s `make_grid(normalize=True)` min-max-stretches degenerate output to full contrast before rendering. A near-uniform noise tensor gets stretched until it looks like a normal-contrast image in TensorBoard — the rendering pipeline hid the failure exactly the way the wrong feature space hid the FID one.

**Lesson:** Compute what a trivial baseline costs on the same objective before reading a flat loss as convergence.

## Challenge 4: Screening Hypotheses Cheaply

Distrust applies to your *explanations*, not just your *measurements*. Once the GAN used the canonical feature definition, its best historical N=510 estimate at that point was ~163, and its losses suggested a tempting hypothesis: **the discriminator (D) may be too strong**. The raw loss magnitudes were not themselves a calibrated dominance diagnostic.

So I [tested it instead of assuming it]({% post_url 2026-06-18-killing-the-d-dominance-hypothesis %}): three single-seed intervention configurations, compared with one baseline under a pre-registered decision rule, bundled an exponential moving average (EMA) of the generator weights, separate learning rates, label smoothing, and, in two of them, reduced D-update frequency. None robustly broke the baseline-equivalent band, which lowered the priority of those settings but did not reject D-dominance generally. A later single DiffAugment run produced a lower same-N estimate, [163 → 118.5]({% post_url 2026-06-19-can-diffaugment-break-the-fid-ceiling %}); without repeated seeds or overfitting diagnostics, that supports a promising intervention rather than proving its mechanism.

The [diffusion audit's difficulty ladder]({% post_url 2026-07-22-dpm-mnist-audit %}) is the same move again, run cheaper. Once the training objective was fixed, full-MNIST generation still came out as speckle, and the tempting hypothesis was "the sampler or architecture is still broken." Training the larger model long enough for a fair verdict on full MNIST would have cost something like 14.6 GPU-hours -- the 5M run's 46,900 steps at the 46M model's measured 1,124.4 ms/step train rate. Instead, the same image path was pointed at strictly easier data: synthetic disks produced solid but irregular blobs (0.000 mid-tone fraction, raw output std 0.593), a single MNIST class ("1") produced correctly-oriented but fragmented strokes, and full MNIST alone stayed speckle. That reprioritized the hypothesis from "the sampler is broken" to "the data is harder than the training budget," for roughly 35 minutes of compute.

The economics matter. A cheap screen can tell you whether to spend the next week on a direction, and the evaluation-leakage audit is the same move pointed inward.

**Lesson:** Challenging your own evaluation is cheaper than having a reviewer or production challenge it for you.

## Results: The Common Law Across Three Pipelines

A single-scalar metric is a **compression of the truth**, and the compression artifacts live in the pipeline that produced it — not in the scalar:

| | generative (FID) | detection (mAP) | diffusion (val loss) |
|---|---|---|---|
| headline | 0.24 (non-standard; canonical N=510 draw ~205) | 0.91 (near-train) | 0.9425 (equals a 2-scalar baseline) |
| where it broke | feature space + input pipeline | the train/val split (sampling) | the objective (missing forward posterior, one confirmed defect) + the sample rendering |
| the smell | "too good vs literature" | "too good vs reality (false positives)" | "converged vs visibly noisy samples" |
| the fix | pin extractor/pipeline/N | split by clip, disjoint probes, same seed and schedule | diff the reference implementation line by line; render with a fixed inverse mapping |
| reusable artifact | [FID checklist]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %}) | [anti-fooling rules]({% post_url 2026-06-14-detector-evaluation-leakage-self-audit %}) | [difficulty ladder]({% post_url 2026-07-22-dpm-mnist-audit %}) |

```mermaid
flowchart TD
    M["a single-number metric"] --> P["the pipeline behind it<br/>(features, resize, split, sampling, seed)"]
    P --> T["what the number actually measures"]
    H["the headline you report"] -.->|"only honest if"| T
```

The practical rule all three projects converged on: **never quote a metric you have not tried to break.** A same-tensor real-vs-real score near zero checks only the accumulator identity path; add independent splits and preprocessing perturbations. Split by the unit that leaks, check probe overlap by file hash, and use literature ranges only as audit triggers unless protocols match. The number is a claim; the pipeline is the evidence.

## A portable discipline

Strip the domains away and the same checklist-of-checklists is left:

1. **Distrust the metric.** Know what the scalar compresses; pin the pipeline; use same-set identity and independent-split controls; sanity-check against literature without claiming comparability. ([FID]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %}) / [mAP]({% post_url 2026-06-14-detector-evaluation-leakage-self-audit %}) versions.)
2. **Distrust the split.** Split by the unit that leaks (clip, patient, scene), and verify disjointness by hash, not by name.
3. **Distrust the explanation.** Pre-register a decision rule and use a cheap screen to reprioritize; change one variable and repeat seeds before making a causal rejection.
4. **Lead with the cleanest number**, and label the rosier one with an asterisk.

None of this starts with a bigger GPU. It starts by treating the first number as provisional until its scope and failure modes have been tested.

## Limitations

- As with the D-dominance sweep, the difficulty ladder is a prioritization result, not a causal proof — it makes one explanation more worth chasing first, not the only one left standing.
- A causal rejection needs one-factor ablations, repeated seeds, uncertainty and mechanism-specific diagnostics; the D-dominance sweep was a prioritization result, not that stronger experiment.

## Conclusion

1. The most useful thing I did across these projects was audit what each output meant: the FID that read 0.24, the near-train mAP that read 0.91, the diffusion loss that read 0.9425, and the "obvious" reason the GAN was stuck.
2. Measure the pipeline, not just the scalar.
3. Design experiments that distinguish screening evidence from causal evidence.

**Numbers eat pipelines.** The habit of auditing what a number is made of transferred between a detector, a GAN, and a diffusion model with little else in common.

## Resources

- **Generative-metric thread** — ["Your FID of 0.24 Isn't Near-Perfect"]({% post_url 2026-06-18-troubleshooting-fid-wrong-feature-space %}) and the ["FID reporting checklist"]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %})
- **Detection-metric thread** — ["Held-Out in Name Only" (evaluation self-audit)]({% post_url 2026-06-14-detector-evaluation-leakage-self-audit %}) and ["When 0.91 mAP Still Fails"]({% post_url 2026-06-11-rtmdet-safety-gear-false-positives %})
- **Diffusion-model thread** — ["Your Loss Converged. The Model Learned Two Numbers."]({% post_url 2026-07-22-dpm-mnist-audit %}) and the [audited repository](https://github.com/youngunghan/Deep-Unsupervised-Learning-using-Nonequilibrium-Thermodynamics)
- **GAN code** — [audited `fix/correctness-audit` commit `e666baa`](https://github.com/youngunghan/MS-CLIP-GAN-Multi-Stage-Text-to-Image-Generation-with-CLIP-Guided-Synthesis/tree/e666baa)
- **Cheap hypothesis screening** — ["Testing a Hypothesis Cheaply"]({% post_url 2026-06-18-killing-the-d-dominance-hypothesis %})
- **Leakage, generally** — Kaufman et al., *Leakage in Data Mining* (ACM TKDD, 2012) ([ACM](https://dl.acm.org/doi/10.1145/2382577.2382579))
