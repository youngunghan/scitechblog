---
title: "[Troubleshooting] Cannot Import _NewEmptyTensorOp: Deformable DETR Reads torchvision 0.19 as 0.1"
date: 2026-12-27 13:00:00 +0900
categories: [Development, Troubleshooting]
tags: [deformable-detr, detr, torchvision, pytorch, object-detection]
description: "Deformable DETR reads torchvision 0.19 as 0.1 and fails to import _NewEmptyTensorOp. Delete the version block and use PyTorch's interpolate."
image:
  path: assets/img/posts/troubleshooting/torchvision-version-slice.webp
  alt: The version 0.19.1 with its first three characters 0.1 boxed, and below it the check that 0.1 is less than 0.5, which gives True
author: seoultech
---

## Introduction

You clone Deformable DETR or MOTR, install current versions of PyTorch and torchvision, and the import of `util/misc.py` stops with `ImportError: cannot import name '_NewEmptyTensorOp'`. The file reads only the first three characters of the torchvision version, so 0.19.1 looks like 0.1, and the file runs its code for very old versions. SOLQ, SeqFormer, Meta-DETR and VisTR read the version in the same way, and [one command removes the error in all six](#solution).

Two other version checks in DETR code fail in different ways:

- [`ImportError` for `_LinearWithBias`](#solution-1): Conditional DETR with PyTorch 2
- [`NameError` for `_output_size`](#solution-2): DINO, DAB-DETR, DN-DETR and Grounding DINO, when they resize an empty tensor, such as the masks of an image without objects

## Problem 1: `ImportError` for `_NewEmptyTensorOp`

### Symptom

- **Expected:** `import util.misc` finishes without an error.
- **Actual:** the `ImportError` below. With the requirements installed, `python main.py --help` stops with the same error.
- **Reproduction:** the commands below, on an unchanged clone.
- **Environment:** Ubuntu 24.04.4 on WSL2, Python 3.10.20, torch 2.4.1+cpu, torchvision 0.19.1+cpu.

```bash
git clone https://github.com/fundamentalvision/Deformable-DETR.git
cd Deformable-DETR
git checkout 11169a60c33333af00a4849f1808023eba96a931
python -c "import util.misc"
```

That commit was the newest on December 27, 2026. The error, with paths shortened:

```text
Traceback (most recent call last):
  File "<string>", line 1, in <module>
  File ".../Deformable-DETR/util/misc.py", line 32, in <module>
    from torchvision.ops.misc import _NewEmptyTensorOp
ImportError: cannot import name '_NewEmptyTensorOp' from 'torchvision.ops.misc' (.../site-packages/torchvision/ops/misc.py)
```

I tried the unchanged file with six version pairs (CPU builds). 0.29.2 was the newest torchvision on PyPI on December 27, 2026.

| torchvision | torch | Python | Import |
|---|---|---|---|
| 0.6.1 | 1.5.1 | 3.8.20 | works |
| 0.7.0 | 1.6.0 | 3.8.20 | works |
| 0.9.1 | 1.8.1 | 3.9.25 | works |
| 0.10.0 | 1.9.0 | 3.9.25 | fails |
| 0.19.1 | 2.4.1 | 3.10.20 | fails |
| 0.29.2 | 2.16.0 | 3.12.3 | fails |

With the three failing versions, MOTR, SOLQ, SeqFormer and Meta-DETR show the same message. VisTR stops with `cannot import name '_new_empty_tensor' from 'torchvision.ops'`.

### Root Cause

Deformable DETR's [`util/misc.py`](https://github.com/fundamentalvision/Deformable-DETR/blob/11169a60c33333af00a4849f1808023eba96a931/util/misc.py#L28-L32) has these lines:

```python
# needed due to empty tensor bug in pytorch and torchvision 0.5
import torchvision
if float(torchvision.__version__[:3]) < 0.5:
    import math
    from torchvision.ops.misc import _NewEmptyTensorOp
```

`torchvision.__version__` is a string, and the slice `[:3]` keeps its first three characters:

1. `"0.19.1"[:3]` is `"0.1"`, and `"0.29.2"[:3]` is `"0.2"`. The version of a CUDA build begins in the same way (`0.19.1+cu121`).
2. `float("0.1") < 0.5` is `True`, so Python runs the branch for versions below 0.5.
3. That branch imports `_NewEmptyTensorOp`, a class that [torchvision 0.4.2](https://github.com/pytorch/vision/blob/v0.4.2/torchvision/ops/misc.py#L18) has and [0.5.0](https://github.com/pytorch/vision/blob/v0.5.0/torchvision/ops/misc.py) (January 2020) does not.

In the error, `<string>` is your `-c` command, and line 32 is the import in the wrong branch.

VisTR's check has [only a branch for versions below 0.7](https://github.com/Epiphqny/VisTR/blob/445c9e4e787a1fb3c959d7e7bb6ecf809bdac155/util/misc.py#L20-L22), and 0.1 and 0.2 are below 0.7 too. So it imports `_new_empty_tensor`, which [torchvision 0.9.0 removed](https://github.com/pytorch/vision/releases/tag/v0.9.0).

The check was right when it was written: Deformable DETR's newest commit is from December 2020, and 0.10.0, the first release that the slice reads wrongly, came in June 2021. A [comment from July 2021](https://github.com/fundamentalvision/Deformable-DETR/issues/85#issuecomment-880894039) on issue #85 says: "The code only checks the first 3 characters so it thinks you are on version 0.1".

### Analysis

Deformable DETR's `util/misc.py` has two branches for old versions: one for versions below 0.5, and one for the other versions below 0.7. The second check asks "is this torchvision older than 0.7?" Here are three ways to ask that question. The third needs the package `packaging` (`pip install packaging`); the fix below does not.

```python
from packaging import version

v = "0.19.1"
slice_check = float(v[:3]) < 0.7
split_check = float(v.split(".")[1]) < 7
parse_check = version.parse(v) < version.parse("0.7")
```

The right answer is "no" in every column; wrong answers are bold.

| Check | 0.9.1 | 0.19.1 | 1.0.0 |
|---|---|---|---|
| slice | no | **yes** | no |
| split | no | no | **yes** |
| parse | no | no | no |

There is no torchvision 1.0.0 yet; I only gave the text `"1.0.0"` to the three checks. Python's version specification compares release numbers [part by part, as numbers](https://packaging.python.org/en/latest/specifications/version-specifiers/#final-releases). The original DETR has used `packaging` since [October 2021](https://github.com/facebookresearch/detr/commit/b9048ebe86561594f1472139ec42327f00aba699).

### Solution

This command is only for Deformable DETR, MOTR, SOLQ, SeqFormer, Meta-DETR and VisTR. It deletes the version checks and replaces the file's own `interpolate` function with PyTorch's. Use it only if you have not changed `util/misc.py`, because it would also remove your own changes in these two places. If you have changed the file, make the edits by hand. The part before `&&` stops it if the file differs from your last commit, but it does not notice changes that you have committed. Run the command in the folder that `git clone` created, the one with `main.py` and `util/`:

```bash
git diff --quiet HEAD -- util/misc.py && perl -0pi -e '
  s/^# needed due to empty tensor bug.*?import _output_size[^\n]*\n//ms;
  s/^def interpolate\(.*?torchvision\.ops\.misc\.interpolate\([^\n]*/interpolate = torch.nn.functional.interpolate/ms;
' util/misc.py
git diff --stat HEAD -- util/misc.py
```

The last command should show 1 insertion and 52 deletions (23 in VisTR). If you see other numbers, compare `git diff HEAD -- util/misc.py` with the two edits below and make the missing ones by hand. An error message usually means that you are in the wrong folder, or that your copy is not a Git clone (a ZIP download, for example). In such a copy, make both edits by hand. (Tested with Perl 5.38 on Ubuntu.)

These are the two edits. Both are needed, because `interpolate` uses names from the deleted block. The line numbers are those of the unchanged Deformable DETR file, so make the second edit first. In the other repositories, search for the first and the last line of each part:

```diff
@@ lines 28 to 59: delete @@
-# needed due to empty tensor bug in pytorch and torchvision 0.5
-import torchvision
-if float(torchvision.__version__[:3]) < 0.5:
-    (28 more lines)
-    from torchvision.ops.misc import _output_size
@@ lines 483 to 502: replace @@
-def interpolate(input, size=None, scale_factor=None, mode="nearest", align_corners=None):
-    (18 more lines)
-        return torchvision.ops.misc.interpolate(input, size, scale_factor, mode, align_corners)
+interpolate = torch.nn.functional.interpolate
```

After the command or the edits by hand, check the result with an *empty batch* of masks (size 0 in the first dimension, like the masks of an image without objects):

```bash
python -c "
import torch
from util.misc import interpolate
masks = torch.zeros(0, 1, 480, 640)
print(interpolate(masks, size=(240, 320)).shape)
"
```

It should print `torch.Size([0, 1, 240, 320])`.

**Why you can delete this code:**

- In `util/misc.py`, only the repository's own `interpolate` uses the names from the deleted block, and no other file imports them from there. That function adds support for empty batches, and its docstring says that it "can go away" once PyTorch supports them.
- PyTorch has supported them [since 1.5.0](https://github.com/pytorch/pytorch/releases/tag/v1.5.0), and none of the six repositories asks for an older PyTorch ([Deformable DETR: 1.5.1 or newer](https://github.com/fundamentalvision/Deformable-DETR#requirements)).
- For tensors that are not empty, the old function already calls PyTorch's `interpolate`: directly in its branch for torchvision below 0.7, and otherwise through `torchvision.ops.misc.interpolate`, which [has been PyTorch's own function](https://github.com/pytorch/vision/blob/v0.7.0/torchvision/ops/misc.py#L39) since torchvision 0.7.0.
- In torchvision's issue tracker, a member of the PyTorch organization [recommended the same replacement](https://github.com/pytorch/vision/issues/4264#issuecomment-897467195) (August 2021).

The test with the empty batch passed in each of the six repositories with each of the six version pairs in the Symptom table. I did not run training.

With the requirements installed, `python main.py --help` now gets past `util/misc.py` (tested with torchvision 0.19.1). If it stops with `No module named 'MultiScaleDeformableAttention'`, or in VisTR with `cannot import name '_C' from 'models.dcn'`, you still have to compile the CUDA operator of the repository, as its README says ([Deformable DETR](https://github.com/fundamentalvision/Deformable-DETR#compiling-cuda-operators), [VisTR](https://github.com/Epiphqny/VisTR#installation)). I did not run that step.

If you do not want to change the file, use an environment with torchvision 0.9.1, PyTorch 1.8.1 and Python 3.7 to 3.9 ([torchvision](https://github.com/pytorch/vision#installation) allows Python 3.6 to 3.9 for it, and [Deformable DETR](https://github.com/fundamentalvision/Deformable-DETR#requirements) asks for 3.7 or newer).

**Lesson:** Delete a version check once every version that you support has the feature.

## Problem 2: `ImportError` for `_LinearWithBias` in Conditional DETR

### Symptom

- **Expected:** `python main.py --help` prints its help text.
- **Actual:** the `ImportError` below.
- **Reproduction:** `python main.py --help` in a clone of [Conditional DETR](https://github.com/Atten4Vis/ConditionalDETR) at commit `8ea7c3f`, with its requirements installed.
- **Environment:** the same as in Problem 1. The error also appears with torch 2.16.0, but not with torch 1.9.0.

The last lines, with paths shortened:

```text
  File ".../ConditionalDETR/models/attention.py", line 30, in <module>
    from torch.nn.modules.linear import _LinearWithBias
ImportError: cannot import name '_LinearWithBias' from 'torch.nn.modules.linear' (.../site-packages/torch/nn/modules/linear.py)
```

### Root Cause

`_LinearWithBias` exists in [PyTorch 1.8.1](https://github.com/pytorch/pytorch/blob/v1.8.1/torch/nn/modules/linear.py#L104), but no longer in [1.9.0](https://github.com/pytorch/pytorch/blob/v1.9.0/torch/nn/modules/linear.py#L109). So [line 29 of `models/attention.py`](https://github.com/Atten4Vis/ConditionalDETR/blob/8ea7c3f3fff49cd287855d4f13cc12a6066bc8e9/models/attention.py#L29-L32) should ask "is this PyTorch older than 1.9?":

```python
if float(torch.__version__.split('.')[0]) == 0 or (float(torch.__version__.split('.')[0]) == 1 and float(torch.__version__.split('.')[1])) < 9:
    from torch.nn.modules.linear import _LinearWithBias
```

The parenthesis closes before `< 9`. So Python first computes `major == 1 and minor` (the first two numbers of the version), and then compares the result with 9:

1. With PyTorch 1.x, the result is the minor number, for example 8.0 for 1.8.1. The comparison is right.
2. With PyTorch 2, `major == 1` is `False`, and so is the result. Python counts `False` as 0, so `False < 9` is `True`, and Python runs the branch for old versions.

The check came in May 2022 ([pull request #23](https://github.com/Atten4Vis/ConditionalDETR/pull/23)), before PyTorch 2.0 (March 2023).

### Solution

In lines 29 and 50 of `models/attention.py`, move the last closing parenthesis from before the `<` to after the number. The diff shows only the end of the lines:

```diff
@@ line 29 @@
-...split('.')[1])) < 9:
+...split('.')[1]) < 9):
@@ line 50 @@
-...split('.')[1])) < 7:
+...split('.')[1]) < 7):
```

Line 50 makes the same mistake in a check for version 1.7. With only line 29 changed, `main.py` therefore stops on PyTorch 2 with `No module named 'torch._overrides'`: this module has been called [`torch.overrides`](https://github.com/pytorch/pytorch/blob/v1.7.0/torch/overrides.py) since PyTorch 1.7.0. With both lines changed, `python main.py --help` prints its help text (torch 1.9.0, 2.4.1 and 2.16.0). I did not run training.

**Lesson:** Try each version check with the text of the next major version, such as `"2.0.0"`.

## Problem 3: `NameError` for `_output_size` With Masks in DINO

### Symptom

In DINO, DAB-DETR, DN-DETR and Grounding DINO, the function `interpolate` in `util/misc.py` fails for an empty tensor, such as the masks of an image without objects. These repositories call it only to resize masks, so without masks their own code does not reach the error. Training with masks is unsupported or untested in the first three, as the answers in their issues say ([DINO](https://github.com/IDEA-Research/DINO/issues/129#issuecomment-1296743439), [DAB-DETR](https://github.com/IDEA-Research/DAB-DETR/issues/28#issuecomment-1132783350), [DN-DETR](https://github.com/IDEA-Research/DN-DETR/issues/14#issuecomment-1152125361)).

- **Expected:** an empty batch of masks (size 0 in the first dimension) is resized to `(0, 1, 240, 320)`.
- **Actual:** the `NameError` below.
- **Reproduction:** the command below, in a DINO clone at commit `d84a491`.
- **Environment:** the same as in Problem 1. The same `NameError` appears with torchvision 0.7.0, 0.9.1, 0.10.0 and 0.29.2.

```bash
python -c "
import torch
from util.misc import interpolate
masks = torch.zeros(0, 1, 480, 640)
print(interpolate(masks, size=(240, 320)).shape)
"
```

The last lines, with paths shortened:

```text
  File ".../DINO/util/misc.py", line 553, in interpolate
    output_shape = _output_size(2, input, size, scale_factor)
NameError: name '_output_size' is not defined. Did you mean: 'output_shape'?
```

DAB-DETR and DN-DETR stop at the same line. In Grounding DINO, import `interpolate` from `groundingdino.util.misc`; it stops at line 680. DINO's own [`resize()`](https://github.com/IDEA-Research/DINO/blob/d84a491d41898b3befd8294d1cf2614661fc0953/datasets/transforms.py#L129-L131) sends the masks of each image through this function.

### Root Cause

[Line 26](https://github.com/IDEA-Research/DINO/blob/d84a491d41898b3befd8294d1cf2614661fc0953/util/misc.py#L26) of DINO's `util/misc.py` stores the answer to "is this torchvision older than 0.7?", and [line 547](https://github.com/IDEA-Research/DINO/blob/d84a491d41898b3befd8294d1cf2614661fc0953/util/misc.py#L547) uses it:

```python
__torchvision_need_compat_flag = float(torchvision.__version__.split('.')[1]) < 7
```

```python
    if __torchvision_need_compat_flag < 0.7:
```

1. With torchvision 0.7.0 to 0.29.2, the flag is `False`, so the file does not import `_output_size`.
2. Python counts `False` as 0, so `False < 0.7` is `True`, and `interpolate` runs the branch for old versions.
3. In that branch, a tensor with elements goes to PyTorch's function and is resized correctly. An empty tensor goes to `_output_size`, which was not imported.

The hint `Did you mean: 'output_shape'?` only shows a similar name and does not help.

### Solution

In line 547 of `util/misc.py` (Grounding DINO: line 676 of `groundingdino/util/misc.py`), delete `< 0.7`:

```diff
-    if __torchvision_need_compat_flag < 0.7:
+    if __torchvision_need_compat_flag:
```

Then the test command from the Symptom section prints `torch.Size([0, 1, 240, 320])`, in all four repositories and with all six version pairs of Problem 1. The edit does not add training with masks to these repositories.

> Do not run the Perl command of Problem 1 here: DINO still needs `import torchvision` for `torchvision._is_tracing()` in [line 378](https://github.com/IDEA-Research/DINO/blob/d84a491d41898b3befd8294d1cf2614661fc0953/util/misc.py#L378).
{: .prompt-warning }

**Lesson:** A successful import does not mean that the version check is right.

## Conclusion

Results with torchvision 0.10.0, 0.19.1 and 0.29.2 at the newest commits on December 27, 2026 (each link goes to the file with the check):

- **`ImportError` in `util/misc.py`** ([Problem 1](#solution)): [Deformable DETR](https://github.com/fundamentalvision/Deformable-DETR/blob/11169a60c33333af00a4849f1808023eba96a931/util/misc.py), [MOTR](https://github.com/megvii-research/MOTR/blob/8690da3392159635ca37c31975126acf40220724/util/misc.py), [SOLQ](https://github.com/megvii-research/SOLQ/blob/97f537ccc3284f7317c99fea1e05567df6663282/util/misc.py), [SeqFormer](https://github.com/wjf5203/SeqFormer/blob/94272384dfa357dab6c4a6cc08af4e5073942fb5/util/misc.py), [Meta-DETR](https://github.com/ZhangGongjie/Meta-DETR/blob/5879617d23e37cbf1dfcd6837da81a527e153985/util/misc.py), [VisTR](https://github.com/Epiphqny/VisTR/blob/445c9e4e787a1fb3c959d7e7bb6ecf809bdac155/util/misc.py)
- **`ImportError` in `models/attention.py`**, only with PyTorch 2 ([Problem 2](#solution-1)): [Conditional DETR](https://github.com/Atten4Vis/ConditionalDETR/blob/8ea7c3f3fff49cd287855d4f13cc12a6066bc8e9/models/attention.py)
- **`NameError` for an empty tensor**, such as the masks of an image without objects ([Problem 3](#solution-2)): [DINO](https://github.com/IDEA-Research/DINO/blob/d84a491d41898b3befd8294d1cf2614661fc0953/util/misc.py), [DAB-DETR](https://github.com/IDEA-Research/DAB-DETR/blob/723ddb80e95dbd3c9a2e4ef68c1e0fa9319167cf/util/misc.py), [DN-DETR](https://github.com/IDEA-Research/DN-DETR/blob/ff3902a20d521ead052d1243ff249b19bc1ce531/util/misc.py), [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO/blob/856dde20aee659246248e20734ef9ba5214f5e44/groundingdino/util/misc.py)
- **Works:** [DETR](https://github.com/facebookresearch/detr/blob/29901c51d7fe8712168b8d0d64351170bc0f83e0/util/misc.py) (needs `packaging`; I tested the import and an empty batch of masks)

**Key Takeaways:**

1. Compare versions with `packaging`, not by slicing or splitting the string.
2. Try each check with an old version, your version and the next major version.
3. Search your clone for such checks:

   ```bash
   grep -rnE '__version__(\[|\.split)' --include='*.py' .
   ```

   In the unchanged Deformable DETR, it finds lines 30, 57, 490 and 498 of `util/misc.py`.

Related post: [pinning exact package versions for another detector, RTMDet]({% post_url 2026-06-13-troubleshooting-mmdetection-rtmdet-single-gpu %}).
