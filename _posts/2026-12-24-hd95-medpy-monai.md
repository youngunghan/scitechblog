---
title: "Same Two Masks, HD95 of 0 mm in MedPy and 46 mm in MONAI"
date: 2026-12-24 21:00:00 +0900
categories: [AI, Medical AI]
tags: [image-segmentation, model-evaluation, reproducibility, hausdorff-distance, medical-imaging]
description: "MedPy and MONAI use different formulas for HD95, so the same masks can score 0.00 or 45.62 mm: when they disagree, how large the gap is on real masks, and what to report."
author: seoultech
image:
  path: assets/img/posts/hd95-medpy-monai/cover.webp
  alt: "A true mask and a predicted mask with one false blob, seen from the side. HD95 is 0.00 mm in MedPy, 45.62 mm in MONAI and 45.03 mm in DeepMind's package"
math: true
cite: true
---

## Introduction

One pair of 3D masks can have an HD95 of 0.00 mm in MedPy and 45.62 mm in MONAI. HD95, the 95th percentile Hausdorff distance, measures how far apart the surfaces of two masks are, and lower is better. Besides the masks, the value depends on choices in the code, such as the formula, the rule for a missed organ and the voxel spacing. This post tests all three on synthetic masks, shows how large the gap is on real masks in a published study, and lists [what to report](#challenge-4-what-to-write-next-to-an-hd95-value) so that others can compare their values with yours.

> **Setup.** I ran the example on a CPU with Python 3.12, PyTorch 2.8.0, NumPy 2.5.5 and SciPy 1.18.1. The masks are arrays of 96×96×96 voxels. Nothing is random, so there is no seed. The script is in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: One Name, Different Formulas

I built one pair of masks and scored it with three libraries.

| Library | HD95 | Version |
|---|---:|---|
| MedPy | 0.00 mm | 0.5.2 |
| MONAI | 45.62 mm | 1.6.2 |
| DeepMind surface-distance | 45.03 mm | 0.1, commit `ab4f900` |

The true mask is a ball with a radius of 20 mm on a grid of 1 mm voxels. The prediction is the same ball plus a small false ball, which I call the false blob. The blob has a radius of 5 mm and lies about 45 mm from the surface of the true ball. The two masks overlap almost perfectly. With $P$ for the predicted mask and $G$ for the true mask, the Dice score is close to 1, its best value:

$$
\text{Dice} = \frac{2\,|P \cap G|}{|P| + |G|} = 0.992
$$

### The Two Formulas

HD95 starts from two lists of distances. List $a$ holds the distance from each surface voxel of the prediction to the nearest surface voxel of the true mask. List $b$ goes the other way, from the true mask to the prediction. In MedPy and MONAI, the surface is the outer layer of voxels, the ones that disappear when the mask is eroded once.

The plain Hausdorff distance is the largest distance in either list. All three libraries report 54.28 mm for this pair. HD95 uses the 95th percentile, $p_{95}$, instead, so that a few far voxels do not decide the value. With two lists, there is more than one way to do that:

- **Max formula** (MONAI): $\max\big(p_{95}(a),\, p_{95}(b)\big)$, the larger of the two percentiles
- **Joined formula** (MedPy): $p_{95}\big(\text{concat}(a, b)\big)$, one percentile over both lists put together, with repeated values kept

You can read both in the code of [MONAI](https://github.com/Project-MONAI/MONAI/blob/1.6.2/monai/metrics/hausdorff_distance.py#L243-L245) and [MedPy](https://github.com/loli/medpy/blob/3fbdf6c9608ebba9734e7a32a4d0642f022f0815/medpy/metric/binary.py#L413-L416). [DeepMind's package](https://github.com/google-deepmind/surface-distance/blob/ab4f900a207aece549bc9befb19d8904f302a99f/surface_distance/metrics.py#L324-L362) uses the max formula with a different surface. It places the surface between the voxels and weights each distance by the area of its piece of surface, so its values can differ from MONAI's.

| Formula | Libraries |
|---|---|
| Max | MONAI, DeepMind surface-distance, Metrics Reloaded, pymia |
| Joined | MedPy, seg-metrics, EvaluateSegmentation |
| Average | Plastimatch |

This grouping is from [Podobnik and Vrtovec](https://arxiv.org/abs/2410.02630v2). Plastimatch averages the two percentiles instead of taking the larger one. The authors trace the percentile form to a 1993 paper by Huttenlocher et al., which used the max formula. They also write that joining the lists can bias the value when one list is much longer than the other. The [paper behind the Metrics Reloaded library](https://doi.org/10.1038/s41592-023-02151-z) defines HD95 with the max formula as well.

### Why MedPy Says 0.00 and MONAI Says 45.62

The true ball has 4,026 surface voxels, and the false blob has 222. List $a$ has 4,248 values: 4,026 zeros from the true ball and 222 distances between 45.03 and 54.28 mm from the blob. List $b$ has 4,026 values, all zero, because the surface of the true ball is also part of the predicted surface.

A 95th percentile becomes large once about 5% of its list is large. The blob makes up 5.2% of list $a$, so MONAI reports 45.62 mm. It makes up only 2.7% of both lists together (222 of 8,274 values), so MedPy reports 0.00 mm.

The same calculation works for any prediction that is perfect except for one false structure far away. Say the true mask has $N$ surface voxels and the false structure has $n$. Then the false structure makes up $n/(N+n)$ of list $a$ and $n/(2N+n)$ of the joined list. Set each fraction to 5% and solve for $n$. From about this size on, the structure shows:

- Max formula: $n = N/19$, or 5.3% of the true surface. For this ball, that is 212 voxels.
- Joined formula: $n = 2N/19$, or 10.5% of the true surface. For this ball, that is 424 voxels.

The blob has 222 surface voxels, or 5.5% of the true surface, so it lies between the two limits. The max formula sees it and the joined formula does not. Right at a limit, HD95 can lie between 0 and the distance to the blob, because MONAI and MedPy interpolate between neighboring values of the sorted list. These limits count surface voxels, so they do not apply exactly to DeepMind's package, which weights by area.

![HD95 against the surface of the false blob. The max formula jumps from 0 to about 46 mm at 5.3% of the true surface, the joined formula to about 44 mm at 10.5%](/assets/img/posts/hd95-medpy-monai/hd95-vs-blob-size.webp)
_HD95 for false blobs with radii from 2 to 9 mm. I computed the distances with SciPy and the percentiles with NumPy, and the values match MONAI and MedPy to two decimal places. The circles mark the example with the 5 mm blob._

Below about 5.3% of the true surface, MONAI and MedPy both report 0.00 mm. With a radius of 4.5 mm instead of 5 mm, DeepMind's package reports 0.00 mm as well. This is by design: the Metrics Reloaded paper recommends HD95 instead of the plain Hausdorff distance when spatial outliers should be ignored.

Two libraries with the max formula can disagree too. With a radius of 4.6 mm, DeepMind's package reports 43.89 mm, and MONAI still reports 0.00 mm. The two libraries measure the surface differently. In DeepMind's calculation, the blob makes up 5.02% of the predicted surface area. In MONAI's, it makes up only 4.42% of the surface voxels. Only the first share is above 5%. To try other sizes, change the blob radius in the script at the end.

A missed structure works the same way. If the 5 mm blob is in the true mask and missing from the prediction, the three libraries give the same values as in the first table. The same limits apply, but here $N$ counts only the part of the true surface that the prediction found.

### How Large the Gap Is on Real Masks

I built my pair to make the gap large. [Podobnik and Vrtovec](https://arxiv.org/abs/2410.02630v2) compared libraries on 1,559 pairs of 3D masks of organs in the head and neck. The two masks of a pair show the same organ, drawn by two clinical experts, so this is not a test of a model. The table shows each library's HD95 minus that of DeepMind's package (commit `1f805ce`), after the masks were resampled to voxels of 1×1×1 mm. The numbers are from Table 4 of their paper, and SD is the standard deviation. The study used MONAI 1.5.0, which gives the same value for my pair as version 1.6.2. For Metrics Reloaded, the study lists the same mean, SD, minimum and maximum as for MONAI. For pymia, all four are 0.00 mm.

| Library | Mean (SD), mm | Min to max, mm | Formula |
|---|---:|---:|---|
| MONAI 1.5.0 | 0.22 (0.28) | -4.42 to 1.88 | Max |
| MedPy 0.5.2 | -0.67 (1.61) | -17.3 to 1.00 | Joined |
| seg-metrics 1.2.8 | -1.06 (1.86) | -19.2 to 0.79 | Joined |
| EvaluateSegmentation | 2.96 (2.75) | -0.13 to 17.1 | Joined |
| Plastimatch 1.10.0 | -1.80 (5.74) | -115 to 1.00 | Average |

A negative number means that the library reports a smaller distance than DeepMind's package, so the result looks better. On average, MedPy was about 0.9 mm below MONAI (-0.67 minus 0.22). The largest differences are much bigger than the averages.

The authors write that joining the lists, combined with the way MedPy and seg-metrics extract the surface, generally lowers the values. EvaluateSegmentation (commit `4cff08d`) joins the lists too, but its values are higher on average. It measures only from the voxels that the two masks do not share, and the authors write that this shifts the lists toward larger distances. They trace the -115 mm of Plastimatch to averaging the two percentiles. They also warn that changing only the library can give a statistically significant improvement on the same segmentations.

**Lesson:** Compare two HD95 values only when the same code computed both.

## Challenge 2: What a Missed Organ Does to the Average

Suppose the true mask contains an organ and the predicted mask is empty. There is no predicted surface, so there is no distance to measure. MedPy raises a `RuntimeError`, while MONAI 1.6.2 and DeepMind's package return infinity. Public evaluation code turns this case into different values. In the table, NaN means "not a number", "left out" means that the mean skips the case, and BraTS is the Brain Tumor Segmentation challenge.

| Evaluation code | Missed organ | HD95 from |
|---|---|---|
| [TransUNet](https://github.com/Beckschen/TransUNet/blob/02ef0010b36eb8328b5e689eadaf613602edf9b8/utils.py#L48-L58) and [Swin-Unet](https://github.com/HuCaoFighting/Swin-Unet/blob/f48f623e226e25b6e395c37207915c50aaa9c776/utils.py#L48-L58) | 0 | MedPy |
| [nnU-Net v1](https://github.com/MIC-DKFZ/nnUNet/blob/db16c6cef5fdd5a180159184e46b58bcca670446/nnunet/evaluation/metrics.py#L332-L347) (HD95 enabled) | NaN, left out | MedPy |
| [BraTS 2023](https://github.com/rachitsaluja/BraTS-2023-Metrics/blob/43c905242b2eecf421d4ab2da7af8ece9777d322/metrics.py#L170-L173) (full image) | 374 | DeepMind |
| MONAI 1.5.0 and 1.6.1 | NaN, left out | MONAI |
| MONAI 1.6.2 | Infinity | MONAI |

TransUNet and Swin-Unet use the same function. For a missed organ, it returns a Dice of 0 and an HD95 of 0 without calling MedPy. TransUNet's [test script](https://github.com/Beckschen/TransUNet/blob/02ef0010b36eb8328b5e689eadaf613602edf9b8/test.py#L56-L58) adds the values of all cases and divides by the number of cases. So a missed organ gets the best possible HD95, which can make the average look better.

The same function returns a Dice of 1 and an HD95 of 0 when the model predicts an organ that is not in the true mask. Those are the scores of a perfect prediction. I ran the function to confirm both cases, but I did not check how often they occur in published results.

In nnU-Net v1, HD95 is one of the [advanced metrics](https://github.com/MIC-DKFZ/nnUNet/blob/db16c6cef5fdd5a180159184e46b58bcca670446/nnunet/evaluation/evaluator.py#L53-L58), which are [off by default](https://github.com/MIC-DKFZ/nnUNet/blob/db16c6cef5fdd5a180159184e46b58bcca670446/nnunet/evaluation/evaluator.py#L152). For a missed organ it is NaN, and the [mean skips NaN values](https://github.com/MIC-DKFZ/nnUNet/blob/db16c6cef5fdd5a180159184e46b58bcca670446/nnunet/evaluation/evaluator.py#L380-L381) by default, so the average does not show the miss. The evaluation in nnU-Net v2 [stores Dice, intersection over union and voxel counts](https://github.com/MIC-DKFZ/nnUNet/blob/758f192ac5d3fbdc27c82661c9d3186548c21a85/nnunetv2/evaluation/evaluate_predictions.py#L177-L205), but no HD95.

The code of the BraTS 2023 challenge [replaces infinity with 374](https://github.com/rachitsaluja/BraTS-2023-Metrics/blob/43c905242b2eecf421d4ab2da7af8ece9777d322/metrics.py#L403). Its `Legacy_HD95` covers the full image. The same code also reports an HD95 that is scored lesion by lesion.

MONAI's result for a missed organ changed from version 1.6.1 to version 1.6.2. In versions 1.5.0 and 1.6.1, `HausdorffDistanceMetric(percentile=95)` returns NaN, and the mean skips the case. If the model misses the organ in every case, nothing is left to average, and these versions report a mean of 0 for it, the best possible value.

Version 1.6.2, released on 18 November 2026, returns infinity, and the mean becomes infinite. The [pull request for this change](https://github.com/Project-MONAI/MONAI/pull/9096) explains that the NaN came from interpolating between two infinite distances, and that with it "the reported HD95 improves as the model finds fewer structures".

What should go into the average instead? Check the masks first, because the returned value does not always say how many masks were empty. DeepMind's package returns infinity for one empty mask and for two. MONAI 1.6.1 returns NaN in both cases. MONAI 1.6.2 returns infinity for one empty mask and NaN for two, and its mean leaves the NaN cases out.

- **One empty mask:** [Podobnik and Vrtovec](https://arxiv.org/abs/2410.02630v2) call infinity the most mathematically consistent value, but it makes the mean infinite. If you need a finite number, they suggest the image diagonal, for example. The Metrics Reloaded paper also recommends the worst possible value in place of NaN.
- **Two empty masks:** The model is right to predict nothing. Podobnik and Vrtovec call 0 mm the most consistent value, and the BraTS code [uses 0 too](https://github.com/rachitsaluja/BraTS-2023-Metrics/blob/43c905242b2eecf421d4ab2da7af8ece9777d322/metrics.py#L167-L168).

**Lesson:** Check for empty masks yourself, and decide which value they get before you average.

## Challenge 3: The Voxel Spacing Is Easy to Leave Out

TransUNet and Swin-Unet call MedPy without `voxelspacing`, and MedPy then [assumes a spacing of 1](https://github.com/loli/medpy/blob/3fbdf6c9608ebba9734e7a32a4d0642f022f0815/medpy/metric/binary.py#L391) in every direction. The result is in voxels, not in millimeters, unless a voxel measures 1 mm in every direction. The code of [nnU-Net v1](https://github.com/MIC-DKFZ/nnUNet/blob/db16c6cef5fdd5a180159184e46b58bcca670446/nnunet/evaluation/evaluator.py#L297-L301) and [BraTS 2023](https://github.com/rachitsaluja/BraTS-2023-Metrics/blob/43c905242b2eecf421d4ab2da7af8ece9777d322/metrics.py#L145) reads the spacing from the prediction file.

As a test, I put the slices 3 mm apart and shifted the 20 mm ball by one slice. All three libraries reported 3.00 mm. When I left the spacing out, MedPy and MONAI reported 1.00, the shift in voxels. DeepMind's package does not run without a spacing.

**Lesson:** Pass the voxel spacing of each image, and check the unit of the result.

## Challenge 4: What to Write Next to an HD95 Value

1. The library and its version or commit. Podobnik and Vrtovec [ask for both](https://arxiv.org/abs/2410.02630v2).
2. The voxel spacing you passed and the unit of the result. They also ask you to check units and voxel sizes.
3. How many cases had an empty prediction, an empty true mask or both, and what value you gave each. The same paper advises you to check for empty masks yourself and not to rely on the tool's output alone.
4. Whether the same code scored your model and every baseline. If a published value comes from other code, recompute it from the baseline's predicted masks or leave it out of the comparison.
5. How many structures the model missed and how many false structures it added. HD95 can miss small ones completely.

In a paper, the first four items fit in a few sentences:

> HD95 (mm) was computed with DeepMind surface-distance (commit ab4f900) and the voxel spacing of each image. In N of M cases only the prediction was empty, and in L cases only the true mask was empty. These cases count as the image diagonal. In K cases both masks were empty, and these count as 0 mm. The same code scored every baseline.

Which library should you use? To compare with a published result, use the code of that study if you can, as a [2024 paper](https://doi.org/10.1007/978-3-031-72114-4_30) by Podobnik and Vrtovec advises. If you are free to choose, they recommend DeepMind's package among the tools that calculate on the voxel grid. The 2024 paper calls it "the most accurate and robust" of five tools. MedPy was not one of the five. In 2025 the same authors released [MeshMetrics](https://arxiv.org/abs/2509.05670). It reads the same voxel masks, but computes HD95 on surface meshes made from them. They report that it is more accurate than established tools.

## Results

Each of the three choices changes the value while the masks stay the same:

| Choice in the code | HD95 |
|---|---:|
| Formula: MedPy | 0.00 mm |
| Formula: MONAI | 45.62 mm |
| Missed organ: TransUNet | 0 |
| Missed organ: MONAI 1.6.2 | Infinity |
| Voxel spacing: passed | 3.00 mm |
| Voxel spacing: left out | 1.00 voxels |

The formula rows show my pair of masks, the next two an empty predicted mask, and the last two the ball shifted by one slice of 3 mm. With the spacing, all three libraries gave 3.00 mm. Without it, MedPy and MONAI gave 1.00 voxels. On the real masks of [Podobnik and Vrtovec](https://arxiv.org/abs/2410.02630v2), MedPy's HD95 was on average 0.67 mm lower than that of DeepMind's package, but 17.3 mm lower for one pair.

## What Didn't Work / Limitations

- **PyTorch 2.16.0 did not work.** MONAI 1.6.2 fails on import with it (`module 'torch.jit' has no attribute 'interface'`), so I used PyTorch 2.8.0.
- **The shapes are synthetic.** I chose the blob size where the two formulas disagree.
- **I ran three libraries.** These are MedPy, MONAI and DeepMind's package. For the other libraries I rely on the numbers of Podobnik and Vrtovec.
- **I did not rerun any benchmark.** I read the evaluation code at the commits linked above, so nothing here says how much a published value would change.

## Conclusion

1. **The formula is part of the number.** MedPy takes one percentile over the distances of both directions. MONAI and DeepMind's package take one percentile per direction and keep the larger one.
2. **The rule for a missed organ is part of it too.** The same miss counts as 0 in the evaluation function of TransUNet and Swin-Unet, drops out of the mean in MONAI 1.6.1, and makes the mean infinite in MONAI 1.6.2.
3. **Compare HD95 values only when the same code computed them.** Score your model and every baseline with the same library version, voxel spacing and rule for empty masks, and write these next to the number.

HD95 can miss small structures completely, so also report how many structures the model missed or added.

## Reproduction

The script prints every HD95 value in the first table and in the [Results](#results) table. It takes a few seconds on a CPU. The pinned versions need Python 3.12 or 3.13.

```bash
pip install medpy==0.5.2 monai==1.6.2 torch==2.8.0 numpy==2.5.5 scipy==1.18.1 \
  "git+https://github.com/google-deepmind/surface-distance.git@ab4f900a207aece549bc9befb19d8904f302a99f"
```

Save this as `hd95_example.py`:

```python
import numpy as np
import surface_distance as sd
import torch
from medpy.metric.binary import dc, hd95
from monai.metrics import compute_hausdorff_distance
from scipy.ndimage import binary_erosion, distance_transform_edt

SPACING = (1.0, 1.0, 1.0)  # voxel size in mm
THICK = (3.0, 1.0, 1.0)  # slices 3 mm apart

def ball(center, radius, spacing=SPACING):
    """Voxels within radius (mm) of a center voxel."""
    grid = np.indices((96, 96, 96))
    steps = zip(grid, center, spacing)
    return sum((s * (g - c)) ** 2 for g, c, s in steps) <= radius**2
# end def

def surface(mask):
    return mask & ~binary_erosion(mask)
# end def

def distances(source, target):
    """From each surface voxel of source to the surface of target."""
    away = distance_transform_edt(~surface(target), sampling=SPACING)
    return away[surface(source)]
# end def

def as_tensor(mask):
    """MONAI expects the shape (batch, channel, x, y, z)."""
    return torch.from_numpy(mask[None, None].astype("float32"))
# end def

def monai_hd95(pred, truth, spacing=None):
    return compute_hausdorff_distance(
        as_tensor(pred), as_tensor(truth),
        include_background=True, percentile=95, spacing=spacing,
    ).item()
# end def

def deepmind_hd95(pred, truth, spacing):
    surfels = sd.compute_surface_distances(truth, pred, spacing)
    return sd.compute_robust_hausdorff(surfels, 95)
# end def

def transunet_hd95(pred, truth):
    """The HD95 that calculate_metric_percase in TransUNet returns."""
    if pred.sum() > 0 and truth.sum() > 0:
        return hd95(pred, truth)
    # end if
    return 0
# end def

# Challenge 1: a ball and a false blob
truth = ball((40, 40, 40), 20)
pred = truth | ball((80, 80, 80), 5)
a, b = distances(pred, truth), distances(truth, pred)
max_formula = max(np.percentile(a, 95), np.percentile(b, 95))
joined_formula = np.percentile(np.concatenate([a, b]), 95)

print(f"Dice            {dc(pred, truth):.3f}")
print(f"MedPy           {hd95(pred, truth, voxelspacing=SPACING):.2f} mm")
print(f"MONAI           {monai_hd95(pred, truth, SPACING):.2f} mm")
print(f"DeepMind        {deepmind_hd95(pred, truth, SPACING):.2f} mm")
print(f"max formula     {max_formula:.2f} mm")
print(f"joined formula  {joined_formula:.2f} mm")

# Challenge 2: the model misses the organ
empty = np.zeros_like(truth)

print("\nMissed organ")
print(f"TransUNet       {transunet_hd95(empty, truth)}")
print(f"MONAI           {monai_hd95(empty, truth, SPACING)}")

# Challenge 3: the ball shifted by one slice of 3 mm
truth = ball((40, 40, 40), 20, THICK)
pred = np.roll(truth, 1, axis=0)

print("\nSpacing passed")
print(f"MedPy           {hd95(pred, truth, voxelspacing=THICK):.2f} mm")
print(f"MONAI           {monai_hd95(pred, truth, THICK):.2f} mm")
print(f"DeepMind        {deepmind_hd95(pred, truth, THICK):.2f} mm")
print("\nSpacing left out")
print(f"MedPy           {hd95(pred, truth):.2f} voxels")
print(f"MONAI           {monai_hd95(pred, truth):.2f} voxels")
```

Then run it:

```bash
python hd95_example.py
```

Output:

```text
Dice            0.992
MedPy           0.00 mm
MONAI           45.62 mm
DeepMind        45.03 mm
max formula     45.62 mm
joined formula  0.00 mm

Missed organ
TransUNet       0
MONAI           inf

Spacing passed
MedPy           3.00 mm
MONAI           3.00 mm
DeepMind        3.00 mm

Spacing left out
MedPy           1.00 voxels
MONAI           1.00 voxels
```

MONAI also prints a warning that the prediction is empty.

## Resources

- **Code** — [script for the chart and the cover](https://github.com/youngunghan/scitechblog/blob/master/tools/figures/hd95_libraries.py)
- **Library comparison** — Podobnik and Vrtovec, *Understanding implementation pitfalls of distance-based metrics for image segmentation*, 2025 ([arXiv:2410.02630v2](https://arxiv.org/abs/2410.02630v2))
- **Earlier comparison** — Podobnik and Vrtovec, *HDilemma: Are Open-Source Hausdorff Distance Implementations Equivalent?*, MICCAI 2024 ([paper](https://doi.org/10.1007/978-3-031-72114-4_30), [open page](https://papers.miccai.org/miccai-2024/375-Paper2469.html))
- **MeshMetrics** — Podobnik and Vrtovec, *MeshMetrics: A Precise Implementation of Distance-Based Image Segmentation Metrics*, 2025 ([arXiv:2509.05670](https://arxiv.org/abs/2509.05670))
- **Choosing metrics** — Maier-Hein, Reinke et al., *Metrics reloaded: recommendations for image analysis validation*, Nature Methods 2024 ([paper](https://doi.org/10.1038/s41592-023-02151-z), [arXiv:2206.01653v8](https://arxiv.org/abs/2206.01653v8) with NaN values on page 84 and HD95 on pages 131 and 169)
- **Change in MONAI 1.6.2** — [pull request 9096](https://github.com/Project-MONAI/MONAI/pull/9096)
- **Libraries** — [MedPy](https://github.com/loli/medpy), [MONAI](https://github.com/Project-MONAI/MONAI), [DeepMind surface-distance](https://github.com/google-deepmind/surface-distance)
- **Related post** — [How to Actually Report FID: A Single-GPU Reproducibility Checklist]({% post_url 2026-06-22-how-to-actually-report-fid-checklist %}), a similar checklist for scoring generated images
