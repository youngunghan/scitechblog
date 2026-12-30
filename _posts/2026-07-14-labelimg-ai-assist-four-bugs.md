---
title: "Four Bugs Unit Tests Could Not Catch by Construction: Building AI-Assisted Labeling in a labelImg Fork"
date: 2026-07-14 21:00:00 +0900
categories: [AI, Computer Vision]
tags: [object-detection, testing, troubleshooting, reproducibility, python]
description: "While adding ONNX YOLO auto-labeling and dataset-level COCO support to a labelImg fork, four real defects slipped past a green unit-test suite: a half-pixel letterbox bias hidden by a self-consistent round-trip test, a COCO basename collision, a stale-reference Qt crash, and sticky fabricated 'stub' detections."
author: seoultech
image:
  path: assets/img/posts/labelimg-ai-assist-four-bugs/cover.webp
  alt: "Four cards summarizing the four testing blind spots in youngunghan/labelImg: self-consistent math (+3.13 px shift at 4K), single-file fixture (silent COCO overwrite), isolated controller (Qt slot ValueError crash), and clean-state default (sticky fake 'stub' boxes)"
math: true
mermaid: true
cite: true
---

## Introduction

Upstream `labelImg` (`HumanSignal/labelImg`, formerly `tzutalin/labelImg`) was archived in February 2024. Maintaining a fork (`youngunghan/labelImg`) to add **AI-assisted labeling** (ONNX YOLOv5/v8 auto-labeling) and **dataset-level COCO JSON** alongside PASCAL VOC, YOLO, and CreateML looked straightforward — and every phase shipped with a green test suite (growing from 30 upstream tests to **221+ tests** across Phases 1–2 by July 14, 2026).

Yet cross-engine code review and end-to-end inspection uncovered **four serious defects that the existing unit tests could not catch by construction**:

1. **A self-consistent round-trip oracle** that missed a half-model-pixel letterbox bias (`+0.78 px` at `1000×995`, **`+3.13 px` at `4000×3981`**) because forward and inverse math only ever talked to each other (`c2ecf8e`).
2. **A single-file fixture** that missed silent COCO annotation corruption when `train/0001.jpg` and `val/0001.jpg` shared a bare basename (`a32acd3`).
3. **An isolated controller test** that missed a process-aborting `ValueError` inside a Qt slot when a user manually deleted a suggested box before dragging the confidence slider (`a32acd3`).
4. **A pre-configured fixture** that missed a fresh install serving fabricated detections from `StubBackend` — and then missed a persisted `'stub'` value in `~/.labelImgSettings.pkl` resurrecting them even after changing the default to `None` (`606335f`, `61a9475`).

This post walks through the exact failure mechanism behind each bug, the structural fix in `youngunghan/labelImg`, and a bonus CI guardrail (`tests/test_doc_citations.py`, `06d3976`) built after `file:line` doc citations drifted four times in a row.

> **Setup.** Every commit hash (`6b48a38`, `a32acd3`, `d324e41`, `c2ecf8e`, `606335f`, `75fb15d`, `8dd3a77`, `06d3976`, `61a9475`) links directly to the public repository `https://github.com/youngunghan/labelImg` (July 13–14, 2026). The minimal mechanics in [Reproduction](#reproduction) run with Python 3.13.9 stdlib only (zero Qt or ONNX Runtime required). Figures generated with NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0 (`tools/figures/labelimg_four_bugs.py`).
{: .prompt-info }

## Architecture Context: The Zero-Dependency Seam and Provisional Filter

To keep `labelImg`'s base installation light (`pyqt5` + `lxml`, no `numpy`/`onnxruntime` required unless installing the `[ai]` extra), the AI layer sits behind a pure-Python seam (`Detection`/`Mask` dataclasses and `ModelBackend`) that knows nothing about Qt or `Shape`:

```mermaid
flowchart LR
    U["User (Ctrl+I / slider / Delete)"] --> MW["MainWindow (Qt)"]
    MW --> C["Canvas & Shape (provisional)"]
    MW --> AC["AssistController"]
    AC --> IS["InferenceService (worker thread)"]
    IS --> MB["ModelBackend (no Qt / no Shape)"]
    MB --> YO["YoloOnnxBackend (optional [ai])"]
    C -->|"save_labels(): if not shape.provisional"| D["VOC / YOLO / CreateML / COCO on disk"]
```

One safety invariant protects disk annotations from unaccepted guesses (`6b48a38`, `labelImg.py:1017`):

```python
shapes = [format_shape(shape) for shape in self.canvas.shapes if not shape.provisional]
```

That seam was clean — which made it even more telling that all four bugs lived in the **boundaries between components**, not inside isolated helper math.

## Challenge 1: The Self-Consistent Round-Trip Oracle (Letterbox 0.5-Pixel Bias, `c2ecf8e`)

When preprocessing an image of size $(W, H)$ into a square YOLO input canvas $(W_{\text{in}}, H_{\text{in}}) = (640, 640)$ with uniform scale $s = \min(W_{\text{in}}/W,\, H_{\text{in}}/H)$, the scaled height is $h' = \operatorname{round}(H \cdot s)$.

In `d324e41`, the inverse and forward paste disagreed whenever the padding leftover $L = H_{\text{in}} - h'$ was **odd**:

- `letterbox_params()` computed the unrounded float offset `inv_pad_y = (in_h - new_h) / 2.0`.
- `_letterbox()` had to paste a real NumPy array at a real integer row, so it computed `top_offset = int(round(pad_y))` using Python 3's **round-half-to-even** (banker's rounding).

The original round-trip unit test looked like:

```python
scale, pad_x, pad_y = letterbox_params(orig_w, orig_h, in_w, in_h)
box_fwd = (x1 * scale + pad_x, y1 * scale + pad_y, ...)
assert inverse_letterbox(box_fwd, scale, pad_x, pad_y, orig_w, orig_h) == (x1, y1, ...)
```

That test is a **tautology**: it never ran `_letterbox()` and never read a single pixel off the pasted tensor, so it reported `0.00000 px` error on *every* resolution — even though every box on an odd-leftover image shifted by:

$$
\Delta y = \frac{\operatorname{round}(L / 2) - L / 2}{s} = \pm \frac{0.5}{s} \;\text{original pixels}.
$$

Because Python 3 rounds `.5` to the nearest **even** integer, the error flips sign depending on the leftover:

| Image ($W \times H \to 640 \times 640$) | Scale $s$ | `new_h` | Leftover $L$ | `inv_pad_y` | `paste_top` | Old round-trip err | Actual bias (`d324e41`) | Shared floor (`c2ecf8e`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `1000 × 995` | `0.6400` | `637` | `3` | `1.5` | `2` | `0.00000 px` | **`+0.78125 px`** | `0.00000 px` |
| `1000 × 992` | `0.6400` | `635` | `5` | `2.5` | `2` | `0.00000 px` | **`−0.78125 px`** | `0.00000 px` |
| `1920 × 1077` | `0.3333` | `359` | `281` | `140.5` | `140` | `0.00000 px` | **`−1.50000 px`** | `0.00000 px` |
| `4000 × 3981` | `0.1600` | `637` | `3` | `1.5` | `2` | `0.00000 px` | **`+3.12500 px`** | `0.00000 px` |

![Two-panel chart showing vertical letterbox box shift under d324e41 alternating between +0.78 px and -0.78 px across heights 986 to 1000 on Panel A, and maximum bias 0.5/scale growing linearly to 3.13 px at 4K on Panel B, contrasted with flat 0.00 px after c2ecf8e](/assets/img/posts/labelimg-ai-assist-four-bugs/letterbox-subpixel-bias.webp)
_Panel A: Actual vertical shift (`paste_top - inv_pad_y`) divided by `scale` across `1000 × h` into `640 × 640`, showing Python banker's rounding flipping sign while the old algebraic round-trip stayed blind at `0.00 px`. Panel B: Worst-case odd-leftover shift `0.5 / scale = W / 1280` across input widths up to `4096 px`._

**Structural fix (`c2ecf8e`):** Derive `(scale, new_w, new_h, pad_x, pad_y)` from **one** helper, `_letterbox_geometry()`, flooring `pad_x = float((canvas_w - new_w) // 2)` and `pad_y = float((canvas_h - new_h) // 2)` so the odd row/column goes consistently to the bottom/right. Both `_letterbox()` and `letterbox_params()` read from that single return value, and the regression test paints a real NumPy canvas and locates the actual first non-pad pixel row in the tensor.

**Lesson:** A round-trip test that never touches the real producer artifact only verifies algebraic symmetry with itself.

## Challenge 2: The Single-File Fixture Blind Spot (COCO Basename Collision, `a32acd3`)

Unlike PASCAL VOC and YOLO (one sidecar per image), COCO stores an entire dataset in **one** JSON file (`images[]`, `annotations[]`, `categories[]`). Because `MainWindow.scan_all_images` walks directories recursively via `os.walk`, two distinct files — `train/0001.jpg` and `val/0001.jpg` — are completely ordinary.

In `6b48a38`, COCO `images[]` entries were keyed on bare basename (`0001.jpg`). Every single-image unit test passed, yet saving both images collapsed them into **1** entry and silently unioned their annotations (`['box_train', 'box_val']`).

**Structural fix (`a32acd3`):** Added `dataset_relative_name(image_path, dataset_path)` in `libs/coco_io.py`, keying each image by its **POSIX forward-slash path relative to the dataset JSON directory** (`train/0001.jpg` vs. `val/0001.jpg` → **2** distinct entries). For legacy basename-only entries, migration is attempted **only** when the basename matches a unique candidate (`len(candidates) == 1`); ambiguous matches are refused instead of silently corrupting boxes.

*(In the same review pass, `load_labels` was also fixed to clear prior shape/item maps before populating, preventing orphan UI items on COCO import.)*

**Lesson:** Fixture topologies must match production directory layouts — if the app walks subdirectories recursively, tests need duplicate basenames in separate subdirectories.

## Challenge 3: The Isolated-Controller Blind Spot (Stale Suggestion List Qt Crash, `a32acd3`)

`AssistController` originally kept a shadow list of active suggestion shapes so moving the confidence slider could re-filter detections without re-running ONNX inference.

That worked as long as only `AssistController` touched suggestions. The moment a user clicked a provisional shape, pressed plain `Delete` (handled directly by `Canvas`/`MainWindow`), and then dragged the confidence slider, the controller tried to remove a dead reference from `canvas.shapes`:

```text
ValueError(list.remove(x): x not in list)
```

Inside a Qt slot, an unhandled `ValueError` aborts the process.

**Structural fix (`a32acd3`):** Stopped mirroring mutable UI state in a shadow list. Provisional shapes are now derived directly from `canvas.shapes`, out-of-band deletions notify the controller via `discard_shape`, and dismissed suggestions stay suppressed instead of resurrecting on the next slider move.

**Lesson:** Never duplicate ownership of mutable UI state across two objects; when an external actor can mutate a collection, derive from the single source of truth.

## Challenge 4: The Pre-Configured Fixture & Sticky Legacy State Blind Spot (Stub Boxes, `606335f` & `61a9475`)

During Phase 1 scaffolding, `DEFAULT_BACKEND` in `libs/inference/registry.py` was set to `'stub'` so the AI menu worked out of the box without installing `onnxruntime`. When the real ONNX backend landed in Phase 2 (`d324e41`), the default was never flipped.

On a fresh install with zero AI configuration, pressing `Ctrl+I` returned **fabricated boxes synthesized from image dimensions** — looking like real model output a user could blindly accept into a training dataset. Tests missed it because every test either passed an explicit backend config or asserted that `StubBackend` worked.

Fixing `DEFAULT_BACKEND = None` (`606335f`) solved fresh installs — **and still failed for existing users.** Why? `MainWindow.closeEvent` unconditionally persisted `assist.backend_name` into `~/.labelImgSettings.pkl`. Anyone who ran an earlier commit and closed the app once now had `'stub'` stored as an *explicit* preference, bypassing `DEFAULT_BACKEND = None` completely and resurrecting fabricated detections on the next launch.

**Structural fix (`61a9475`):**
1. **Read-time sanitization:** `AssistController` treats a persisted `'stub'` as unset at the single choke point where settings are read (logging the event), because no UI or doc ever asked a user to opt into `'stub'`. Explicit in-process `StubBackend` construction remains available for unit tests.
2. **Write-time restraint:** `closeEvent` persists `SETTING_MODEL_BACKEND` only when a real backend is configured, dropping stale keys otherwise.
3. **Test isolation bonus catch:** In the same commit, `tests/test_settings.py` and `tests/test_qt.py` were found not mocking `os.path.expanduser`, so running the suite actually overwrote and deleted the developer's real `~/.labelImgSettings.pkl`.

**Lesson:** Changing a default only protects new users; always test **unconfigured fresh state** *and* **dirty legacy persisted state**.

## Bonus Guardrail: Automating Doc-Citation Drift Out of Existence (`75fb15d`, `8dd3a77`, `06d3976`)

After `file.py:line` references drifted four separate times during rapid Phase 1–2 edits, `tests/test_doc_citations.py` turned doc accuracy into a core CI gate (zero third-party deps, scanning **789 citation groups** across 22 docs files in `8dd3a77`).

Two subtle lint bugs showed up while hardening it:
- **Truncated citations** (`yolo_onnx.py:789-`) initially matched neither the valid nor malformed regex, passing silently — the worst possible failure mode for a lint.
- **Silent regex backtracking** allowed `controller.py:123abc` to backtrack to `:123` and pass as verified. Rejecting trailing word characters — and hyphens in simplified single-pass patterns (`(?![\w-])`) — catches both `controller.py:123abc` and fused Korean postpositions (`labelImg.py:454-473에서`) while still accepting valid closed citations (`` `labelImg.py:454-473`에서 ``).

## Results

| Defect / Guard | Commit | Testing blind spot | Observed failure | Structural fix & new invariant |
|---|---|---|---|---|
| Letterbox 0.5-px bias | `c2ecf8e` | Self-consistent algebraic round-trip | `+0.78 px` (`1000×995`), `−0.78 px` (`1000×992`), **`+3.13 px`** (`4000×3981`) | Single `_letterbox_geometry()` floor helper + painted NumPy tensor E2E test |
| COCO basename collision | `a32acd3` | Single-image / flat-dir fixture | `train/0001.jpg` & `val/0001.jpg` merged into `1` entry | `dataset_relative_name` POSIX key + refuse ambiguous legacy migration |
| Stale suggestion crash | `a32acd3` | Isolated controller unit test | `ValueError` in Qt slot after `Delete` + slider drag | Derive provisional shapes from `canvas.shapes` + `discard_shape` |
| Fresh & sticky `'stub'` | `606335f` · `61a9475` | Only tested configured state | Fake dimension-derived boxes served & resurrected from `.pkl` | `DEFAULT_BACKEND = None` + read-time sanitize + write-time restraint + mock `expanduser` |
| Doc-citation drift | `75fb15d`–`06d3976` | Manual sweeps | Silent stale refs, `controller.py:123abc` mis-accept | Core CI unittest guarding `789` citation groups + meta-tests |

## What Didn't Work / Limitations

- **Scope & fork evolution:** This post analyzes the **July 13–14, 2026 Phase 1–2 commits** (`6b48a38..61a9475`, PyQt5, 221+ tests). Later rounds in the public fork (December 2026 full audits, MobileSAM support, and the PySide6/Qt6 migration) refactored several modules and grew the suite past 1,600 tests; line numbers cited here correspond explicitly to their July 2026 commits (`6b48a38`, `d324e41`, `c2ecf8e`).
- **Stdlib reproduction vs. full GUI/ONNX suite:** The script in [Reproduction](#reproduction) isolates each bug's exact mathematical/state-machine core with Python stdlib only so anyone can run it in milliseconds without Qt or `onnxruntime`. External verification additionally cross-checks `_letterbox` paste offsets on a real NumPy array.
- **Citation lint slack:** In `tests/test_doc_citations.py` (`8dd3a77`), symbol checking uses `slack = 2` to tolerate decorators and multi-line signatures, so a 1-line shift trips only the line-count check while a 6-line shift trips the symbol check.

## Conclusion

1. **Break tautological oracles.** Never validate a producer's coordinate math solely against its inverse — inspect the actual painted tensor, serialized file, or rendered frame.
2. **Mirror production topology and interleaving.** If production walks nested folders or allows direct user deletion, fixtures must contain duplicate basenames and interleaved actions.
3. **Test zero-config and dirty legacy states.** Default values guard only fresh installs; persisted config files turn yesterday's implicit defaults into tomorrow's sticky bugs.
4. **Automate recurring drift and meta-test your lints.** A lint with a silent regex hole is worse than no lint at all because it prints green over broken input.

## Reproduction

Save the script below as `labelimg_four_bugs_repro.py` and run `python3 labelimg_four_bugs_repro.py` (Python standard library only, zero external packages):

```python
"""Minimal stdlib reproduction of four testing blind spots in youngunghan/labelImg."""

from __future__ import annotations

import posixpath
import re


def buggy_letterbox(orig_w: int, orig_h: int, in_w: int = 640, in_h: int = 640):
    """Mirror d324e41: float pad in inverse, int(round(pad)) in forward paste."""
    scale = min(float(in_w) / float(orig_w), float(in_h) / float(orig_h))
    new_h = max(1, int(round(orig_h * scale)))
    inv_pad_y = (float(in_h) - new_h) / 2.0
    paste_top = int(round(inv_pad_y))
    y_true = 100.0
    alg_err = ((y_true * scale + inv_pad_y) - inv_pad_y) / scale - y_true
    actual_bias = ((y_true * scale + paste_top) - inv_pad_y) / scale - y_true
    return scale, new_h, inv_pad_y, paste_top, alg_err + 0.0, actual_bias + 0.0


def fixed_letterbox(orig_w: int, orig_h: int, in_w: int = 640, in_h: int = 640):
    """Mirror c2ecf8e: single integer floor pad shared by both paste and inverse."""
    scale = min(float(in_w) / float(orig_w), float(in_h) / float(orig_h))
    new_h = min(max(1, int(round(orig_h * scale))), int(in_h))
    pad_y = float((int(in_h) - new_h) // 2)
    paste_top = int(pad_y)
    y_true = 100.0
    actual_bias = ((y_true * scale + paste_top) - pad_y) / scale - y_true
    return scale, new_h, pad_y, paste_top, actual_bias + 0.0


def demo_coco_collision():
    paths = ["train/0001.jpg", "val/0001.jpg"]
    buggy_db: dict[str, list[str]] = {}
    for p, box in zip(paths, ["box_train", "box_val"]):
        buggy_db.setdefault(posixpath.basename(p), []).append(box)
    fixed_db: dict[str, list[str]] = {}
    for p, box in zip(paths, ["box_train", "box_val"]):
        fixed_db.setdefault(posixpath.normpath(p), []).append(box)
    legacy_candidates = [k for k in fixed_db if posixpath.basename(k) == "0001.jpg"]
    migration_allowed = len(legacy_candidates) == 1
    return len(buggy_db), buggy_db["0001.jpg"], len(fixed_db), migration_allowed


def demo_stale_suggestion_crash():
    canvas = ["sug_0", "sug_1"]
    tracked = list(canvas)  # Shadow list inside old AssistController
    canvas.remove("sug_0")  # Manual Delete outside controller
    try:
        canvas.remove(tracked[0])  # Slider re-filter hits stale reference
        buggy_outcome = "no_error"
    except ValueError as exc:
        buggy_outcome = f"ValueError({exc})"
    canvas2 = ["sug_0", "sug_1"]
    dismissed: set[str] = set()
    canvas2.remove("sug_0")
    dismissed.add("sug_0")  # discard_shape notification
    remaining = [s for s in canvas2 if s not in dismissed]
    return buggy_outcome, remaining


def demo_stub_backend_resurrection():
    def build_backend(selected: str | None) -> str | None:
        return selected

    def read_backend_fixed(persisted: str | None) -> str | None:
        return None if persisted in (None, "", "stub") else persisted

    old_default = "stub"
    fresh_fixed = build_backend(None)
    legacy_pickle = {"model/backend": "stub"}
    buggy_reloaded = build_backend(legacy_pickle.get("model/backend"))
    sanitized_reloaded = build_backend(read_backend_fixed(legacy_pickle.get("model/backend")))
    return old_default, fresh_fixed, buggy_reloaded, sanitized_reloaded


def demo_citation_lint():
    old_pat = re.compile(r"([A-Za-z0-9_./-]+\.py:\d+(?:-\d+)?)")
    # Reject trailing word chars or hyphenated digits to prevent backtracking
    new_pat = re.compile(r"([A-Za-z0-9_./-]+\.py:\d+(?:-\d+)?)(?![\w-])")
    s_malformed = "controller.py:123abc"
    s_ko_fused = "labelImg.py:454-473에서"
    s_ko_valid = "`labelImg.py:454-473`에서"
    return {
        "old_backtrack": old_pat.search(s_malformed).group(1),
        "new_malformed": bool(new_pat.search(s_malformed)),
        "new_korean_fused": bool(new_pat.search(s_ko_fused)),
        "new_korean_valid": bool(new_pat.search(s_ko_valid)),
    }


def main() -> None:
    print("BUG1_LETTERBOX:")
    for w, h in ((1000, 995), (1000, 992), (1920, 1077), (4000, 3981)):
        _, nh, ip, pt, alg, act = buggy_letterbox(w, h)
        _, _, sp, _, fact = fixed_letterbox(w, h)
        print(
            f"  {w}x{h} | new_h={nh} leftover={640-nh} inv_pad={ip:.1f} paste_top={pt}"
            f" | alg_err={alg:+.5f}px actual={act:+.5f}px | fixed_pad={sp:.1f} fixed={fact:+.5f}px"
        )
    print("\nBUG2_COCO_COLLISION:", demo_coco_collision())
    print("BUG3_STALE_SUGGESTION:", demo_stale_suggestion_crash())
    print("BUG4_STUB_BACKEND:", demo_stub_backend_resurrection())
    print("BONUS_CITATION_LINT:", demo_citation_lint())


if __name__ == "__main__":
    main()
```

## References

- **Fork repository:** [youngunghan/labelImg](https://github.com/youngunghan/labelImg) (upstream archived: [HumanSignal/labelImg](https://github.com/HumanSignal/labelImg)).
- **Referenced commits:** [`6b48a38`](https://github.com/youngunghan/labelImg/commit/6b48a387cd6cf2f9d1ebbf172d4d31d634c7575d) (Phase 1), [`a32acd3`](https://github.com/youngunghan/labelImg/commit/a32acd3eb64f32e555a0224e05202764e8c794f2) (COCO collision + Qt crash), [`d324e41`](https://github.com/youngunghan/labelImg/commit/d324e41bdda1ed20831d7be133e457f978e18615) (ONNX YOLO backend), [`c2ecf8e`](https://github.com/youngunghan/labelImg/commit/c2ecf8e055bed7c4a43591bd425e34ee6d0ec23a) (letterbox fix), [`606335f`](https://github.com/youngunghan/labelImg/commit/606335f7b9c75eb44701aca2d9c6aed3b2042703) (`DEFAULT_BACKEND = None`), [`61a9475`](https://github.com/youngunghan/labelImg/commit/61a9475d79fa91b50555871edaebfe5085905d33) (sticky `'stub'` + `expanduser`), [`75fb15d`](https://github.com/youngunghan/labelImg/commit/75fb15df948efb562b5ba38b354d6e06be2a3be3) / [`8dd3a77`](https://github.com/youngunghan/labelImg/commit/8dd3a77406e03a054e6ce8a27cf687ac0728433e) / [`06d3976`](https://github.com/youngunghan/labelImg/commit/06d397609b009e72c6f4ea0eb30577db4d395613) (doc-citation CI lint).
- Related audits on this blog: [Same Two Masks, HD95 of 0 mm in MedPy and 46 mm in MONAI](https://youngunghan.github.io/scitechblog/posts/hd95-medpy-monai/), [Why F1 = 90% on Event-Only Clips Still Fails in Rail CCTV](https://youngunghan.github.io/scitechblog/posts/event-f1-blind-spot-cctv-specificity/), and [Numbers Eat Pipelines](https://youngunghan.github.io/scitechblog/posts/numbers-eat-pipelines/).
