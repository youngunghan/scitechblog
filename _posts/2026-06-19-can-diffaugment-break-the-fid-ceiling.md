---
title: "Can DiffAugment Break the FID-160 Ceiling? A Limited-Data Remedy on a 2,490-Image CLIP-GAN"
date: 2026-06-19 09:00:00 +0900
categories: [AI, Generative Models]
tags: [gan, diffaugment, clip, text-to-image, fid, data-efficiency, pytorch]
description: "After a discriminator-balance sweep did not help, one DiffAugment run lowered the same-N subset FID estimate from 163 to 118.5 and showed no comparable late degradation through the last evaluated checkpoint."
author: seoultech
image:
  path: assets/img/posts/diffaug-ceiling/baseline-vs-diffaugment.png
  alt: "N=510 FID estimate vs epoch: baseline degrades after epoch 20 while DiffAugment reaches 118.5 at epoch 90"
mermaid: true
cite: true
---

## Introduction

In one training run per condition, DiffAugment reached a best Fréchet Inception Distance (FID) estimate of 118.5 (117.5–123.9 across evaluation orders) on our 510-image test subset, against a baseline minimum of 163. The experiment asks whether symmetric discriminator-side augmentation lowers that same-N estimate in a matched-length run. The model is a multi-stage generative adversarial network (GAN), guided by CLIP (Contrastive Language–Image Pre-training) and trained on 2,490 images.

> **Setup.** Multi-stage CLIP-guided GAN (64→128→256, three stage-wise discriminators), 2,490 train / 510 test (25% of MM-CelebA-HQ captions), single RTX 4060 Ti (8 GB), batch 4, ~210 s/epoch, configured training/data-split seed 42, PyTorch 2.4. FID uses torchmetrics 2048-d pool3 with one fake per test image. At N=510, the 2048-d covariance is rank-deficient and the estimator is biased, so the values are for same-N internal comparison rather than direct comparison with large-sample published FIDs. The historical JSON also predates a fixed evaluation latent seed, leaving additional one-shot sampling noise. Dataset images are licensed, so only metric plots are shown.
{: .prompt-info }

> **Update (2026-12).** The spread of the epoch-90 estimate across evaluation orders (117.5–123.9), stated before only under Reproduction, now appears next to the headline number; the earlier sweep had three intervention configurations and one baseline, not four interventions; and commit ids were updated to the current public history. The reproduction block no longer suggests main's `data_prep.sh`, which does not work with the pinned commit, and now lists the evaluated epochs.
{: .prompt-info }

## Why this experiment

The [previous post]({% post_url 2026-06-18-killing-the-d-dominance-hypothesis %}) found no robust improvement over its baseline from three intervention configurations that bundled an exponential moving average (EMA) of the generator weights, a lower learning rate for the discriminator (D), label smoothing, and, in two of them, reduced D-update frequency. That single-seed sweep lowered the priority of those settings; it did not rule out discriminator dynamics in general.

That left a different testable hypothesis: with only ~2.5k images, symmetric discriminator-side augmentation might improve data efficiency. DiffAugment and StyleGAN2-ADA are established limited-data methods, but a gain from augmentation alone cannot diagnose discriminator memorization without direct train/validation diagnostics.

## Challenge 1: Augmenting Without Splitting Real From Fake

The tempting move is to uncomment the augmentation already sitting (disabled) in the dataloader:

```python
# dataset/dataloader.py — these are real-only transforms, not the symmetric intervention tested here
# T.RandomHorizontalFlip(p=0.5),
# T.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
# T.RandomAffine(degrees=15, translate=(0.1, 0.1), scale=(0.9, 1.1)),
```

That augments **reals only**, so it is not the intervention being evaluated. It can let the discriminator associate augmentation artifacts with the real class and create a real/fake preprocessing mismatch. In DiffAugment's reported CIFAR-10 BigGAN ablation, real-only augmentation worsened FID from 9.6 to as high as 49, while differentiable augmentation of both real and fake reached 8.6. That experiment motivates the symmetric design here; it does not imply every real-only transform must fail in every GAN.

**Lesson:** Apply the augmentation to real and fake alike; augmenting reals only can create a real/fake preprocessing mismatch.

## Challenge 2: Wiring DiffAugment Into the Discriminator

DiffAugment with the standard `color,translation,cutout` policy, wired the GAN-correct way:

```mermaid
flowchart LR
    R["real image"] --> A1["DiffAugment T(.)"]
    F["fake image (from generator G)"] --> A2["DiffAugment T(.)"]
    A1 --> D["Discriminator"]
    A2 --> D
    D -->|"gradient flows back through T(.) to G"| F
    F -.->|"raw fake (no aug)"| C["CLIP contrastive + VGG perceptual"]
```

Concretely:
- **Discriminator sees `T(real)` and `T(fake)`** — the same differentiable transform on both, at all three stages.
- **Gradients flow to the generator through `T(fake)`** (the transforms are differentiable), so G learns to look real *under* augmentation.
- **The CLIP contrastive and VGG perceptual terms use the raw fake** — augmentation is a discriminator-side regularizer, not a change to the perceptual objective.
- **Everything else is the plain baseline** (no EMA/separate D learning rate), so DiffAugment is the only configured treatment difference. With one training run per condition, the observed delta is still an association, not a variance-controlled causal estimate.

And the part that keeps the result honest:

> DiffAugment was used only as a training-time discriminator-side augmentation. Evaluation used raw generator outputs, with no augmentation applied to fakes or reals.

**Lesson:** Keep the augmentation on the discriminator side, and evaluate raw generator outputs.

## Challenge 3: A Pre-Registered Decision Rule

Set before looking at the result:

- **FID < 150** → this run beats the pre-DiffAugment band; repeat it across seeds.
- **150–165** → baseline-equivalent at this resolution; inspect variance before claiming a gain.
- **> 165** → no observed benefit within this budget; do not infer which other factor is the ceiling.

A 50-epoch probe ran first and reached a best of **FID 173**. Its minimum sat near the end of the budget, so I extended the treatment to the same **100-epoch** horizon as the baseline before interpreting the trajectory. The later improvement is consistent with a delayed augmentation benefit; these runs did not directly measure discriminator overfitting.

**Lesson:** Set the rule before looking at the result, and compare runs at the same epoch horizon.

## Results: One Run Crossed the Pre-DiffAugment Band

![Standard FID vs epoch for the baseline and DiffAugment over 100 epochs; the baseline bottoms at epoch 20 then climbs back to 270, while DiffAugment starts slower, crosses the baseline near epoch 45, and falls to about 118 by epoch 90](/assets/img/posts/diffaug-ceiling/baseline-vs-diffaugment.png)
_Baseline vs DiffAugment, 2048-d FID estimated from 510 real/fake samples. The baseline reaches 163 at epoch 20 then degrades to 270; DiffAugment starts slower and reaches 118.5 (117.5–123.9 across evaluation orders) at epoch 90, the last evaluated checkpoint._

| metric | baseline (no aug) | DiffAugment | 
|---|:---:|:---:|
| **best FID** | 163 @ ep20 | **118.5 @ ep90**<br>(117.5–123.9 across<br>evaluation orders) |
| FID @ ep90 (last) | 270 (late degradation) | **118.5**<br>(117.5–123.9 across<br>evaluation orders) |
| Inception Score (IS) @ ep90 (last) | 1.40 | **2.41** |

Reading against the rule, **118.5 < 150**: this historical run's estimate is **27% lower** than the baseline minimum. It also shows no baseline-like late degradation **through epoch 90**, the last evaluated checkpoint. That is not evidence that collapse was permanently eliminated; a longer trajectory was not measured. The exact Inception Score values in the table and the unshared visual inspection point in the same direction, but neither substitutes for repeated seeds or blinded evaluation.

The 118.5 is the historical value. In a July 10 re-evaluation, the same epoch-90 checkpoint measured 117.50 when evaluated alone and 123.86 when evaluated after epoch 0, hence the range in the table and caption.

The 50-epoch probe is the cautionary footnote: its last saved checkpoint was ep45 (FID 196), just before the matched-horizon 100-epoch run showed the later drop (ep50 = 163 → ep60 = 120). Only the longer run exposed that trajectory.

**The narrow headline: in one matched-horizon run, adding DiffAugment coincided with a lower same-N estimate and a different trajectory.** Repeated training and evaluation seeds are needed to estimate the size and reliability of that effect.

## What Didn't Work / Limitations

What this result does and does not prove:

- **It does** show that symmetric, differentiable augmentation is a promising lever in this implementation: the configured DiffAugment run measured substantially lower than the configured baseline.
- **It does not** prove discriminator overfitting was the mechanism. That would require direct diagnostics or an ablation designed to separate regularization, stochastic variance, and other training effects.
- **It does not** prove the model is good in absolute terms. The estimate remains high, but direct comparison with published face-GAN scores is invalid without matching their much larger N and evaluation pipeline. The useful claim is relative and internal.
- **It is not a full-data run.** This tests whether a limited-data *remedy* lowers the *subset* ceiling; the direct test of *scale* is still training on the full dataset. DiffAugment lowering the 2.5k-image floor is consistent with — but not the same as — "more data would help."
- **The endpoint is not a convergence claim.** Epoch 90 is both the minimum and the last evaluated checkpoint. A longer run could improve, flatten, or degrade, so 118.5 is the best observed historical estimate, not a stable asymptote.
- **There is no separate validation split.** The best epoch of each run was picked on the same 510-image test subset on which it is reported (2,490 train / 510 test).

The result does not by itself separate data scarcity from discriminator overfitting or close the balance question universally.

## Conclusion

1. One matched-horizon DiffAugment run measured a lower same-N estimate than the baseline minimum: 118.5 (117.5–123.9 across evaluation orders) against 163.
2. The difference is an association from one run per condition; it does not show that discriminator overfitting was the mechanism.
3. The 50-epoch probe did not expose the later drop, so compare trajectories over the same horizon.

The result supports a narrow conclusion: the pre-DiffAugment ~160 band was not an architecture-wide ceiling, and data-efficiency regularization is worth further study.

## Reproduction

```bash
# audited source commit: e666baa
git checkout e666baa
export PYTHONPATH="$(pwd)"

# build the 2,490 / 510 subset first — data/ is gitignored, nothing ships with the repo
# NOTE: at this pinned commit, experiments/data_prep.sh needs two things first:
#   1. set REPO= to your own checkout (the file holds an absolute path);
#   2. a Conda environment named msclipgan-smoke with `datasets` and Pillow, for the
#      download step (environment.yml creates only msclipgan).
# Use the preparation scripts of this commit together; do not mix in main's version.
bash experiments/data_prep.sh 3000 0.83 sub   # -> data/trainset_sub.zip + data/testset_sub.zip (seed 42)

# train and evaluate inside the msclipgan environment of environment.yml
# DiffAugment: same differentiable transform on real AND fake at the discriminator only
python scripts/train.py --name diffaug100 --data_path data/trainset_sub.zip \
    --use_uncond_loss --use_contrastive_loss --use_mixed_loss \
    --use_diffaugment --diffaugment_policy color,translation,cutout \
    --num_epochs 100 --batch_size 4 --save_freq 10

# standard 2048-d FID/IS curve over the newest matching run (raw fakes, no augmentation)
CKPT="$(ls -dt checkpoints/diffaug100-*/ckpt | head -n 1)"
[ -n "$CKPT" ] || { echo "no diffaug100 checkpoint directory" >&2; exit 1; }
# explicit epochs: `auto` would also evaluate the last checkpoint (epoch 99)
python experiments/eval_curve.py data/testset_sub.zip "$CKPT" 0,10,20,30,40,50,60,70,80,90 out.json
```

The historical values in the results table come from the per-epoch results committed at `e666baa`; the range across evaluation orders comes from the July 10 re-evaluation described under Results. Run from the repository root, this prints the historical values (`sub25` is the baseline run):

```python
import json

for run in ("sub25", "diffaug100"):
    with open(f"experiments/results/{run}/eval.json") as f:
        rows = json.load(f)
    # end with
    best = min(rows, key=lambda epoch: rows[epoch]["fid"])
    last = rows["90"]
    print(f"{run}: best FID {rows[best]['fid']:.1f} @ ep{best}, ep90 FID {last['fid']:.1f}, Inception Score {last['is_mean']:.2f}")
# end for
```

```text
sub25: best FID 163.3 @ ep20, ep90 FID 269.6, Inception Score 1.40
diffaug100: best FID 118.5 @ ep90, ep90 FID 118.5, Inception Score 2.41
```

The baseline is a separate run with the same training options: apart from the run name, `experiments/train.sh` and `experiments/run_diffaug.sh` pass the same options except `--use_diffaugment` and `--diffaugment_policy`. Environment: PyTorch 2.4, CLIP ViT-B/32, single RTX 4060 Ti (8 GB). The CUDA version and the [torchmetrics version]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %}) of the historical run were not recorded. DiffAugment and the historical result entered at commit `3bbbb0b`; `e666baa` was the `origin/fix/correctness-audit` tip when this was written — that branch has since advanced (`9fae4d6`) and merged into `main` via pull request #1 (`2ec07ed`), so check out the pinned commit to rerun the historical evaluation schedule. The augmentation is opt-in (`--use_diffaugment`). Training/data split used configured seed 42, but the committed `eval.json` predates evaluator commit `00e8d8e`. That commit adds one run-level `torch.manual_seed(42)` before the checkpoint loop, not a per-checkpoint reset: ep90 measured 117.50 when evaluated alone and 123.86 when evaluated after ep0 in the July 10 audit. Fix checkpoint-level latent reuse, then repeat sampling and training seeds before quoting a confidence interval or a small delta. **Update (2026-07).** Upstream `main` has since fixed the checkpoint-level latent reuse — `experiments/eval_curve.py` now reseeds after loading each checkpoint, so a checkpoint's FID no longer depends on which other epochs share the invocation. Repeated sampling/training seeds and a confidence interval are still not done. The large baseline-vs-DiffAugment direction survived the isolated-checkpoint audit (164.25 vs 117.50), but its uncertainty remains unmeasured.

> **Source-report warning.** The linked commit's `experiments/RESULTS.md` predates this interpretation audit and describes augmentation as the only variable that moved FID. With one training run per condition and order-dependent evaluation noise, that is not a variance-controlled causal estimate. Use the report for artifact paths and implementation provenance; the limitations here supersede its stronger wording.
{: .prompt-warning }

## Resources

- **Source snapshot** — [audited `fix/correctness-audit` commit `e666baa`](https://github.com/youngunghan/MS-CLIP-GAN-Multi-Stage-Text-to-Image-Generation-with-CLIP-Guided-Synthesis/tree/e666baa)
- **DiffAugment** — Zhao et al., *Differentiable Augmentation for Data-Efficient GAN Training*, NeurIPS 2020 ([arXiv:2006.10738](https://arxiv.org/abs/2006.10738); [code](https://github.com/mit-han-lab/data-efficient-gans))
- **StyleGAN2-ADA** — Karras et al., *Training Generative Adversarial Networks with Limited Data*, NeurIPS 2020 ([arXiv:2006.06676](https://arxiv.org/abs/2006.06676))
- **Limited-data GANs** — *GANs with Limited Data: A Survey and Benchmarking*, 2025 ([arXiv:2504.05456](https://arxiv.org/abs/2504.05456))
- **Series** — the metric that made this measurable: ["Your FID of 0.24 Isn't Near-Perfect"]({% post_url 2026-06-18-troubleshooting-fid-wrong-feature-space %}); the model: ["MS-CLIP-GAN Architecture"]({% post_url 2026-06-18-ms-clip-gan-architecture %}); the hypothesis this one follows: ["Testing a Hypothesis Cheaply"]({% post_url 2026-06-18-killing-the-d-dominance-hypothesis %}).
