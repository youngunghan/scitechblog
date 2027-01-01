---
title: "Why RTSP Reconnects Shift Event Timestamps by Whole GOPs — and How to Bound Clock Recovery"
date: 2026-09-29 21:00:00 +0900
categories: [AI, Railroad Science]
tags: [rtsp, video-streaming, opencv, rail-safety, reproducibility, troubleshooting]
description: "When an RTSP client reconnects mid-stream, it lands on the N-th keyframe (N × GOP). Resetting that frame to t = 0 shifts every alert early by whole GOPs — here is how CAP_PROP_PTS grid recovery works, when it silently fails on mixed-GOP streams, and the downstream guards it can break."
author: seoultech
image:
  path: assets/img/posts/rtsp-reconnect-gop-clock-drift/cover.webp
  alt: "Timeline of a 250-frame GOP stream at 30 fps showing an 8.333-second timestamp shift after an RTSP reconnect and how PTS-grid snapping recovers 0.000-second alignment"
math: true
mermaid: true
cite: true
---

## Introduction

In continuous rail station and trackside video analytics, an inference worker often connects to an RTSP stream that restarts between segments. Whenever a client reconnects mid-stream, the decoder cannot start at an arbitrary frame — it joins on the next IDR keyframe, at frame $N \times \text{GOP}$. On a 30 fps feed with a 250-frame GOP ($\Delta_{\text{GOP}} = 250/30\text{ s} \approx 8.333\text{ s}$), one missed keyframe shifts the stream clock by **8.333 seconds**. Resetting the first decoded frame to $t = 0$ pushes every alert whole GOPs early, outside typical event-matching windows.

This post isolates that clock-origin bug with a self-contained synthetic benchmark — no proprietary footage or external dependencies required. **Precondition:** snapping `CAP_PROP_PTS` to a GOP grid recovers $N$ *only* when the RTSP server and capture backend preserve a segment-absolute presentation timeline anchored at frame `0`. When PTS is session-relative (reset to `0` on reconnect), epoch-based, offset, or unavailable, the grid cannot identify $N$ on its own. With that precondition explicit, we compare three origin estimators, show why GOP recovery must default to **off** on mixed-GOP corpora, validate MP4 `stss` boxes rigorously, and examine two downstream state-machine hazards.

> **Setup.** Synthetic 30 fps stream, uniform GOP of 250 frames ($\Delta_{\text{GOP}} = 250/30\text{ s}$, rounded only for display), tolerance window $[-2\,\text{s}, +5\,\text{s}]$, Python 3.13 stdlib only (`math`, `random`, `struct`). Seed: `20260929`. Figures drawn with NumPy 2.3.5, Matplotlib 3.10.6, and Pillow 12.0.0. Complete runnable code in [Reproduction](#reproduction).
{: .prompt-info }

## Challenge 1: Why One Missed Keyframe Breaks Event Windows

With an IDR keyframe every $G$ frames at frame rate $f$ fps, the exact keyframe period is:

$$
\Delta_{\text{GOP}} = \frac{G}{f} = \frac{250}{30}\text{ s} \approx 8.333\text{ s}.
$$

Resetting the $N$-th keyframe ($N \in \{0, 1, 2, \dots\}$) to $t = 0$ shifts every emitted timestamp early by:

$$
t_{\text{emitted}} = t_{\text{true}} - N \cdot \Delta_{\text{GOP}}.
$$

At $N = 1$, a true event at `60.000 s` with tolerance window $[58.000\,\text{s},\, 65.000\,\text{s}]$ is emitted at `51.667 s` (`-8.333 s` drift, **out of window**), turning a correct detection into both an out-of-window false positive and a missed event under strict temporal matching.

```mermaid
flowchart LR
    A["RTSP stream restarted"] --> B["Decoder joins next IDR (N × GOP)"]
    B --> C{"How is t₀ chosen?"}
    C -->|"Naive t₀ = 0"| D["All alerts shifted by -N × Δ_GOP"]
    C -->|"Open latency rounding"| E["Cold-start wait inflates N"]
    C -->|"CAP_PROP_PTS grid snap"| F["Origin locked to N × Δ_GOP (0.000 s residual)"]
```

## Challenge 2: Three Signals — and the FPS Time-Base Trap

When a stream has a known, uniform GOP, three origin signals behave very differently:

1. **Frame `CAP_PROP_PTS` (primary *only* when segment-absolute).** OpenCV documents `CAP_PROP_PTS` (FFmpeg backend only) in an **FPS-based time base**, not seconds. You must divide by the stream frame rate (`pts_raw / fps`) before snapping to $\Delta_{\text{GOP}} = 250/30\text{ s}$: at 30 fps, raw `248` (two frames behind nominal due to decoder reordering) converts to `248 / 30 = 8.267 s` and snaps unambiguously to `N = 1` within `±0.4 s`.
2. **Elapsed time since previous EOF (fallback).** Useful across consecutive reconnects, but unavailable on the first session and stale after abnormal termination.
3. **Open-to-first-frame latency (last resort).** Breaks on cold starts: if the client opens before the server finishes booting, a `13.3 s` wait for an `N = 1` frame rounds to `N = 2` (`+8.333 s` error).

Passing raw `CAP_PROP_PTS` directly as seconds (`fps = 1.0`) fails subtly instead of throwing. Using the exact period $\Delta_{\text{GOP}} = 250/30\text{ s}$ (so $60 \times 250/30 = 500.000\text{ s}$ and $30 \times 250/30 = 250.000\text{ s}$):

- Raw `248` treated as seconds rounds to `N = 30` with exact residual $|248 - 30 \times (250/30)| = 2.000\text{ s} > 0.4\text{ s}$, tripping `pts_off_grid`.
- Raw `250` (an exact keyframe with no reorder offset) treated as seconds rounds to `N = 30` with exact residual $|250 - 30 \times (250/30)| = 0.000\text{ s} \le 0.4\text{ s}$ and $30 \le 60$ — **silently passing** with an error of $250 - 250/30 = +725/3 \approx +241.667\text{ s}$ relative to `N = 1`.

In [Reproduction](#reproduction), `pts_to_seconds(pts_raw, fps)` validates `fps` (`math.isfinite(fps) and fps > 0.0`) before checking `pts_raw` and divides `pts_raw / fps`, while `estimate_gop_n` validates `gop_s`, `grid_tol_s`, and `max_n`, rejects negative PTS (`pts_s < 0.0`), treats `pts_s ≈ 0` as indistinguishable from missing/session-relative PTS, and enforces `math.isfinite` and `n <= max_n` on both timing fallbacks (`<source>_out_of_range`, `ambiguous=True`).

| Scenario | True `N` | Raw PTS (`pts_s`) | EOF (s) | Open delay (s) | Naive err (s) | Latency err (s) | Estimator err (s) | Source | Ambiguous |
|---|---:|---:|---:|---:|---:|---:|---:|---|:---:|
| `warm_n0` | 0 | `0` (`0.000 s`) | — | 1.4 | +0.000 | +0.000 | +0.000 | `open_latency` | `False` |
| `normal_n1` | 1 | `248` (`8.267 s`) | 8.8 | 8.9 | -8.333 | +0.000 | +0.000 | `pts` | `False` |
| `cold_start_n1` | 1 | `248` (`8.267 s`) | — | 13.3 | -8.333 | **+8.333** | +0.000 | `pts` | `False` |
| `rejoin_n2` | 2 | `498` (`16.600 s`) | 17.1 | 17.2 | -16.667 | +0.000 | +0.000 | `pts` | `False` |
| `missing_pts_mid` | 0 | — | — | 3.9 | +0.000 | +0.000 | +0.000 | `open_latency` | **`True`** |
| `stale_eof_huge` | 0 | — | 600.0 | 1.4 | +0.000 | +0.000 | +0.000 | `eof_elapsed_out_of_range` | **`True`** |

In `missing_pts_mid`, a `3.9 s` delay sits only `0.267 s` from the half-GOP midpoint ($250/60 \approx 4.167\text{ s}$), so the estimator sets `ambiguous = True`. In `stale_eof_huge`, a stale `600.0 s` anchor (`N = 72 > max_n = 60`) returns `eof_elapsed_out_of_range` instead of applying an unbounded shift.

Across 50 synthetic sessions (`seed = 20260929`, `N` distribution `{0: 15, 1: 29, 2: 6}` with 5 cold starts) — where every nonzero reconnect (`N = 1, 2`) supplies segment-absolute `CAP_PROP_PTS` and `N = 0` sessions omit PTS (so this aggregate measures PTS-present reconnects plus `N = 0` warm starts, **not** missing-PTS fallback recovery at nonzero `N`):

| Method | Mis-estimated sessions | Max origin residual (s) |
|---|---:|---:|
| Naive `t = 0` reset | 35 / 50 | 16.667 |
| Open-latency rounding | 5 / 50 | 8.333 |
| PTS grid (PTS on `N > 0`; latency on `N = 0`) | **0 / 50** | **0.000** |

![Comparison of alert timestamp errors across four GOP-250 scenarios and a mixed-GOP 90 failure under forced GOP-250 rounding](/assets/img/posts/rtsp-reconnect-gop-clock-drift/gop-clock-drift.webp)
_Timestamp error across four uniform GOP-250 scenarios plus one mixed-GOP 90 failure when GOP-250 recovery is mistakenly forced on. Green band marks the valid $[-2\,\text{s}, +5\,\text{s}]$ tolerance window._

**Lesson:** Verify that your exact sender/backend preserves segment-absolute `CAP_PROP_PTS` (origin `0`) and always divide by `fps` before snapping. Treat missing, session-relative, or unverified PTS as unavailable.

## Challenge 3: Why GOP Correction Must Default to OFF

Turning `GOP = 250` recovery on globally breaks mixed-GOP streams in two distinct ways:

1. **Latency overshoot on shorter GOPs (5th chart bar).** On a `GOP = 90` (`3.000 s`) stream joining at frame `90` (`true_origin = 3.000 s`) with missing PTS and a `4.4 s` open delay, naive `t = 0` is `-3.000 s`, while forced `GOP = 250` rounding snaps to `N = 1` ($250/30 \approx 8.333\text{ s}$) — yielding an error of $+16/3 \approx \mathbf{+5.333\text{ s}}$ (outside $[-2\,\text{s}, +5\,\text{s}]$). The conservative policy rejects the ambiguous fallback and holds `N = 0` (`-3.000 s`), avoiding the overshoot.
2. **Accidental PTS-grid collision.** On a `GOP = 90` stream entering at frame `1260` (`42.000 s`), against an assumed `GOP = 250` grid:

$$
\left|\,42 - 5 \times \frac{250}{30}\,\right| = \left|\,42 - \frac{1250}{30}\,\right| = \frac{1}{3}\text{ s} \approx 0.333\text{ s} \le 0.400\text{ s}.
$$

Without validating the stream's actual GOP up front, `estimate_gop_n` certifies `N = 5`, `source = "pts"`, `ambiguous = False` — a bogus origin.

When local MP4 references are available, prove uniformity by descending only into the sample-table container hierarchy (`moov` → `trak` → `mdia` → `minf` → `stbl` → `stss`) with strict bounds checks — rejecting open-ended (`size == 0`) or 64-bit (`size == 1`) boxes, out-of-range offsets, any `stss` box encountered at the top level or inside those traversed containers outside `(moov, trak, mdia, minf, stbl)`, nonzero FullBox `version`/`flags`, and payload length mismatches (`8 + 4 * count != len(payload)`). Non-traversed payload/metadata boxes such as `mdat` or `udta` are intentionally skipped, and fragmented MP4s (`moof`/`traf`) are out of scope. The complete `validate_stss_gop` implementation lives in [Reproduction](#reproduction) (checking `expected_gop > 0`, single `stss` table, `count >= 2`, `samples[0] == 1`, and uniform gaps equal to `expected_gop`).

| Buffer | Result | Reason |
|---|---|---|
| `valid_250.mp4` | `PASS` | `phase=1, gop=250` |
| `mixed_90.mp4` | `REJECT` | `GOP mismatch: 90 != 250` |
| `single_sync.mp4` | `REJECT` | `cannot verify interval from <2 sync samples` |
| `top_level.mp4` | `REJECT` | `unexpected stss box outside sample table: ()` |
| `truncated.mp4` | `REJECT` | `box b'stss' exceeds parent bounds` |

**Lesson:** Default GOP clock correction to **off**, require explicit opt-in with validated phase-0 uniform intervals, and treat a single sync sample as unmeasurable rather than uniform.

## Challenge 4: Two Downstream Hazards After Fixing the Clock

Shifting every timestamp by $+N \cdot \Delta_{\text{GOP}}$ preserves frame intervals, monotonicity, and session duration, so standard health checks miss two downstream bugs:

1. **Startup guards in absolute stream time.** With `startup_guard_s = 2.0 s`, an incumbent present `0.5 s` after connect is suppressed at `N = 0` (`t_clip = 0.5 <= 2.0`), but at `N = 1` (`offset = 250/30`) the same frame has `t_clip = 8.833 > 2.0` and **fires a spurious alert at `8.833 s`**. Measuring relative to the first observed frame (`t_local = 0.5 <= 2.0`) keeps it suppressed — decide explicitly which policy you want and lock it with a regression test.
2. **Pre-emission ambiguity policy.** Logging `ambiguous = True` *after* emitting an alert does not protect downstream consumers, and retrying a session inside a sequential playlist loop can bind the retry to the *next* segment. Resolve ambiguity **before** emission: `apply_conservative_offset(raw_n, source, ambiguous)` (in [Reproduction](#reproduction)) returns `0` whenever `ambiguous` is `True` or `source != "pts"`, applying a nonzero `N` only when confirmed on the `CAP_PROP_PTS` grid.

## Results

| Metric | Value | Source |
|---|---:|---|
| Keyframe drift at `N = 1` (30 fps, GOP `250`) | `-8.333 s` (misses `[-2, +5]` window) | Challenge 1 |
| Raw `250` mistakenly passed as seconds | Silent `N = 30` (`+241.667 s` error vs `N = 1`) | Challenge 2 |
| Naive `t = 0` / open-latency / PTS grid (`N > 0` PTS, `N = 0` latency) | `35/50` / `5/50` / **`0/50`** wrong (`0.000 s` max residual) | Challenge 2b |
| Mixed GOP 90 (`3.0 s`, `4.4 s` delay) under forced GOP `250` | Latency `+5.333 s` overshoot; conservative holds `-3.000 s` | Challenge 3 |
| False collision on GOP 90 frame `1260` | Exact `1/3 ≈ 0.333 s` residual (`<= 0.4 s`) → false `N = 5` | Challenge 3 |
| Absolute startup guard under `N = 1` | Spurious alert at `8.833 s` (suppressed if observed-relative) | Challenge 4 |

## What Didn't Work / Limitations

- **Unverified PTS timeline assumption.** This synthetic model assumes segment-absolute `CAP_PROP_PTS` anchored at frame `0`. Servers/backends that rebase PTS to `0` per session, use RTP/wall-clock epochs, or carry a nonzero GOP-aligned offset defeat grid snapping unless verified end-to-end against a known reference frame.
- **Client probing tweaks & TCP readiness checks.** Shrinking probe sizes often trades clean `N = 1` joins for failed opens or non-grid frames. Waiting for a listening TCP port avoids cold-start blocking timeouts, but does not prove RTSP readiness or frame-0 alignment.
- **Synthetic scope.** In the 50-session aggregate, every `N > 0` session supplies `CAP_PROP_PTS`, so missing-PTS fallback behavior at nonzero `N` is exercised only in single-case diagnostics (`fallback_eof`, `stale_eof_huge`). The script does not measure real network jitter, B-frame reorder depth > 2, VFR streams, or live end-to-end detector + state-machine accuracy.
- **Hardcoded caps.** `max_n = 60` covers ~500 s at GOP 250, but only ~60 s at GOP 30. Production caps should derive from stream duration.

## Conclusion

1. **Reconnect offset is discrete, not jitter.** Landing on frame $N \times \text{GOP}$ shifts every alert by exact multiples of $\Delta_{\text{GOP}} = 250/30\text{ s}$.
2. **Verify `CAP_PROP_PTS` is segment-absolute and divide by `fps`.** Passing raw ticks as seconds silently accepts exact keyframes (`250 → +241.667 s`), and unverified session-relative/offset PTS cannot recover `N`. In the synthetic suite where `CAP_PROP_PTS` is present on all `N > 0` reconnects with origin `0`, error drops to `0/50` while cold-start latency overshoots by `+8.333 s`.
3. **Default GOP correction to off and guard downstream state.** Validate nested `stss` FullBoxes before enabling correction, choose clip-relative vs observed-relative startup guards explicitly, and apply nonzero shifts only before emission when confirmed unambiguous.

## Reproduction

Save the script below as `rtsp_gop_clock_example.py` (Python standard library only):

```python
"""Deterministic reproduction for RTSP reconnect GOP clock drift analysis."""

from __future__ import annotations

import math
import random
import struct


FPS = 30.0
GOP_FRAMES = 250
GOP_S = GOP_FRAMES / FPS
GRID_TOL_S = 0.4
MAX_PLAUSIBLE_N = 60
WINDOW_PRE_S = 2.0
WINDOW_POST_S = 5.0
CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl"}


class GopValidationError(ValueError):
    """Raised when an ISO BMFF sync-sample table cannot prove a fixed GOP."""


def pts_to_seconds(pts_raw: float | None, fps: float) -> float | None:
    """Convert OpenCV CAP_PROP_PTS (FPS-based time base) to seconds."""
    if not math.isfinite(fps) or fps <= 0.0:
        raise ValueError(f"fps must be finite and positive, got {fps!r}")
    # end if
    if pts_raw is None or not math.isfinite(pts_raw):
        return None
    # end if
    return pts_raw / fps
# end def


def estimate_gop_n(
    pts_raw: float | None,
    eof_elapsed_s: float | None,
    open_latency_s: float | None,
    fps: float = FPS,
    gop_s: float = GOP_S,
    grid_tol_s: float = GRID_TOL_S,
    max_n: int = MAX_PLAUSIBLE_N,
) -> tuple[int, str, bool]:
    """Estimate keyframe index N from raw CAP_PROP_PTS, EOF time, or open latency."""
    if not math.isfinite(gop_s) or gop_s <= 0.0:
        raise ValueError(f"gop_s must be finite and positive, got {gop_s!r}")
    # end if
    if not math.isfinite(grid_tol_s) or grid_tol_s < 0.0:
        raise ValueError(f"grid_tol_s must be finite and non-negative, got {grid_tol_s!r}")
    # end if
    if max_n < 0:
        raise ValueError(f"max_n must be non-negative, got {max_n!r}")
    # end if

    pts_s = pts_to_seconds(pts_raw, fps)
    if pts_s is not None and pts_s < 0.0:
        return 0, "pts_off_grid", True
    # end if
    if pts_s is not None and pts_s > 0.01:
        n = round(pts_s / gop_s)
        residual = abs(pts_s - n * gop_s)
        if n <= max_n and residual <= grid_tol_s:
            return n, "pts", False
        # end if
        return 0, "pts_off_grid", True
    # end if

    for source, elapsed_s in (("eof_elapsed", eof_elapsed_s), ("open_latency", open_latency_s)):
        if elapsed_s is not None and math.isfinite(elapsed_s) and elapsed_s >= 0.0:
            n = round(elapsed_s / gop_s)
            if n > max_n:
                return 0, f"{source}_out_of_range", True
            # end if
            residual = abs(elapsed_s - n * gop_s)
            return n, source, residual > (0.5 * gop_s - grid_tol_s)
        # end if
    # end for

    return 0, "unavailable", True
# end def


def make_box(box_type: bytes, payload: bytes) -> bytes:
    """Pack a standard 32-bit ISO BMFF box."""
    return struct.pack(">I4s", 8 + len(payload), box_type) + payload
# end def


def make_nested_mp4_with_stss(samples: list[int]) -> bytes:
    """Build a minimal moov/trak/mdia/minf/stbl/stss MP4 hierarchy."""
    stss_payload = struct.pack(">II", 0, len(samples)) + struct.pack(
        f">{len(samples)}I", *samples
    )
    stss = make_box(b"stss", stss_payload)
    stbl = make_box(b"stbl", stss)
    minf = make_box(b"minf", stbl)
    mdia = make_box(b"mdia", minf)
    trak = make_box(b"trak", mdia)
    return make_box(b"moov", trak)
# end def


def _find_stss_payloads(
    buf: bytes, start: int, end: int, path: tuple[bytes, ...] = ()
) -> list[bytes]:
    """Recursively collect stss box payloads under moov/trak/mdia/minf/stbl."""
    found: list[bytes] = []
    pos = start
    while pos < end:
        if pos + 8 > end:
            raise GopValidationError("truncated box header")
        # end if
        size, box_type = struct.unpack_from(">I4s", buf, pos)
        if size == 0:
            raise GopValidationError(f"unsupported open-ended box {box_type!r}")
        # end if
        if size == 1:
            raise GopValidationError(f"unsupported 64-bit largesize box {box_type!r}")
        # end if
        if size < 8 or pos + size > end:
            raise GopValidationError(f"box {box_type!r} exceeds parent bounds")
        # end if
        box_end = pos + size
        if box_type in CONTAINER_BOXES:
            found.extend(_find_stss_payloads(buf, pos + 8, box_end, path + (box_type,)))
        elif box_type == b"stss":
            if path != (b"moov", b"trak", b"mdia", b"minf", b"stbl"):
                raise GopValidationError(f"unexpected stss box outside sample table: {path!r}")
            # end if
            found.append(buf[pos + 8 : box_end])
        # end if
        pos = box_end
    # end while
    return found
# end def


def validate_stss_gop(container_bytes: bytes, expected_gop: int) -> tuple[int, int]:
    """Parse nested moov/trak/mdia/minf/stbl/stss with bounds checks and verify GOP."""
    if expected_gop <= 0:
        raise ValueError(f"expected_gop must be positive, got {expected_gop!r}")
    # end if
    payloads = _find_stss_payloads(container_bytes, 0, len(container_bytes))
    if not payloads:
        raise GopValidationError("missing nested moov/trak/mdia/minf/stbl/stss box")
    # end if
    if len(payloads) != 1:
        raise GopValidationError(f"expected 1 stss table, found {len(payloads)}")
    # end if
    payload = payloads[0]
    if len(payload) < 8:
        raise GopValidationError("truncated stss header")
    # end if
    ver_flags, count = struct.unpack_from(">II", payload, 0)
    if ver_flags != 0:
        raise GopValidationError(f"unsupported stss version/flags: {ver_flags:#010x}")
    # end if
    if 8 + 4 * count != len(payload):
        raise GopValidationError("stss payload length does not match declared sample count")
    # end if
    if count < 2:
        raise GopValidationError("cannot verify interval from <2 sync samples")
    # end if
    samples = list(struct.unpack_from(f">{count}I", payload, 8))
    if samples[0] != 1:
        raise GopValidationError(f"nonzero phase: first sync sample is {samples[0]}")
    # end if
    gaps = {b - a for a, b in zip(samples, samples[1:])}
    if len(gaps) != 1:
        raise GopValidationError(f"non-uniform GOP gaps: {sorted(gaps)}")
    # end if
    gop = gaps.pop()
    if gop != expected_gop:
        raise GopValidationError(f"GOP mismatch: {gop} != {expected_gop}")
    # end if
    return samples[0], gop
# end def


def check_startup_guard(
    t_local_s: float, offset_s: float, guard_s: float = 2.0, observed_relative: bool = False
) -> bool:
    """Return True if an alert fires, False if suppressed by startup guard."""
    t_clip_s = offset_s + t_local_s
    t_eval_s = t_local_s if observed_relative else t_clip_s
    return t_eval_s > guard_s
# end def


def apply_conservative_offset(raw_n: int, source: str, ambiguous: bool) -> int:
    """Apply a nonzero GOP shift only when confirmed on the CAP_PROP_PTS grid."""
    if ambiguous or source != "pts":
        return 0
    # end if
    return raw_n
# end def


def main() -> None:
    print("Challenge 1: Keyframe grid and event-window shift")
    true_event_s = 60.0
    win_lo, win_hi = true_event_s - WINDOW_PRE_S, true_event_s + WINDOW_POST_S
    naive_n1_s = true_event_s - GOP_S
    print(f"fps={FPS:.0f}, gop_frames={GOP_FRAMES}, gop_s={GOP_S:.3f}")
    print(f"true_event_s={true_event_s:.3f}, window=[{win_lo:.3f}, {win_hi:.3f}]")
    print(f"naive_N1_s={naive_n1_s:.3f}, drift_s={naive_n1_s - true_event_s:+.3f}, in_window={win_lo <= naive_n1_s <= win_hi}")

    print("\nChallenge 2: Six diagnostic reconnect scenarios (raw CAP_PROP_PTS in FPS units)")
    scenarios = [
        ("warm_n0", 0, 0.0, None, 1.4),
        ("normal_n1", 1, 248.0, 8.8, 8.9),
        ("cold_start_n1", 1, 248.0, None, 13.3),
        ("rejoin_n2", 2, 498.0, 17.1, 17.2),
        ("missing_pts_mid", 0, None, None, 3.9),
        ("stale_eof_huge", 0, None, 600.0, 1.4),
    ]
    for name, true_n, pts_raw, eof_s, lat_s in scenarios:
        est_n, src, ambig = estimate_gop_n(pts_raw, eof_s, lat_s)
        naive_err = -true_n * GOP_S
        lat_n = round(lat_s / GOP_S)
        lat_err = (lat_n - true_n) * GOP_S
        est_err = (est_n - true_n) * GOP_S
        pts_disp = "None" if pts_raw is None else f"{pts_raw:.0f} ({pts_raw / FPS:.3f}s)"
        eof_disp = "None" if eof_s is None else f"{eof_s:.1f}"
        print(
            f"{name:16s} true_n={true_n} pts={pts_disp:14s} eof={eof_disp:5s} est_n={est_n} src={src:24s} "
            f"ambig={str(ambig):5s} naive_err={naive_err:+7.3f} "
            f"lat_err={lat_err:+7.3f} est_err={est_err:+7.3f}"
        )
    # end for

    print("\nChallenge 2: Raw PTS mistakenly treated as seconds (fps=1.0, gop_s=250/30)")
    for label, pts_val in (("raw_248_as_sec", 248.0), ("raw_250_as_sec", 250.0)):
        n_bad, src_bad, amb_bad = estimate_gop_n(pts_val, None, None, fps=1.0)
        res_bad = abs(pts_val - round(pts_val / GOP_S) * GOP_S)
        err_bad = n_bad * GOP_S - GOP_S
        print(
            f"{label:16s} est_n={n_bad:2d} src={src_bad:12s} ambig={str(amb_bad):5s} "
            f"grid_res_s={res_bad:.3f} error_vs_N1_s={err_bad:+.3f}"
        )
    # end for

    print("\nChallenge 2b: 50 synthetic reconnect sessions (seed=20260929)")
    rng = random.Random(20260929)
    naive_wrong = 0
    lat_wrong = 0
    pts_wrong = 0
    max_abs_res = 0.0
    n_counts = {0: 0, 1: 0, 2: 0}
    for i in range(50):
        # 5 cold starts (server late by ~5 s), otherwise warm/reconnect sessions
        if i % 10 == 0:
            true_n = 1
            open_lat = true_n * GOP_S + rng.uniform(4.6, 5.4)
            pts_raw = float(true_n * GOP_FRAMES - 2)
            eof_s = None
        else:
            true_n = rng.choices([0, 1, 2], weights=[12, 30, 8])[0]
            open_lat = true_n * GOP_S + rng.uniform(0.9, 2.5)
            pts_raw = None if true_n == 0 else float(true_n * GOP_FRAMES - 2)
            eof_s = None if true_n == 0 else true_n * GOP_S + rng.uniform(0.3, 1.1)
        # end if
        n_counts[true_n] += 1
        naive_wrong += int(0 != true_n)
        lat_wrong += int(round(open_lat / GOP_S) != true_n)
        est_n, _src, _ambig = estimate_gop_n(pts_raw, eof_s, open_lat)
        pts_wrong += int(est_n != true_n)
        max_abs_res = max(max_abs_res, abs((est_n - true_n) * GOP_S))
    # end for
    print(f"n_distribution={n_counts}")
    print(f"naive_wrong={naive_wrong}/50, latency_wrong={lat_wrong}/50, pts_grid_wrong={pts_wrong}/50")
    print(f"pts_grid_max_origin_residual_s={max_abs_res:.3f}")

    print("\nChallenge 3: Mixed-GOP hazards and nested stss validation")
    gop90_origin_s = 90 / FPS
    gop90_lat_s = 4.4
    gop90_lat_n = round(gop90_lat_s / GOP_S)
    r_n, r_src, r_amb = estimate_gop_n(None, None, gop90_lat_s)
    r_applied = apply_conservative_offset(r_n, r_src, r_amb)
    print(
        f"mixed_gop90_delay true_origin_s={gop90_origin_s:.3f} naive_err_s={0.0 - gop90_origin_s:+.3f} "
        f"lat_err_s={gop90_lat_n * GOP_S - gop90_origin_s:+.3f} policy_applied_n={r_applied} "
        f"policy_ambig={r_amb} policy_err_s={r_applied * GOP_S - gop90_origin_s:+.3f}"
    )

    collision_pts_raw = 1260.0
    collision_s = collision_pts_raw / FPS
    col_n, col_src, col_ambig = estimate_gop_n(collision_pts_raw, None, None)
    print(
        f"gop90_frame_1260_s={collision_s:.3f}, target_5x_gop250_s={5 * GOP_S:.3f}, "
        f"delta_s={abs(collision_s - 5 * GOP_S):.3f}, est_n={col_n}, src={col_src}, ambig={col_ambig}"
    )

    bad_nested = make_box(
        b"moov",
        make_box(b"trak", make_box(b"mdia", make_box(b"minf", make_box(b"stbl", struct.pack(">I4s", 64, b"stss") + b"\x00" * 12)))),
    )
    buffers = [
        ("valid_250.mp4", make_nested_mp4_with_stss([1, 251, 501, 751])),
        ("mixed_90.mp4", make_nested_mp4_with_stss([1, 91, 181, 271])),
        ("single_sync.mp4", make_nested_mp4_with_stss([1])),
        ("top_level.mp4", make_nested_mp4_with_stss([1, 251, 501, 751]) + make_box(b"stss", struct.pack(">III", 0, 1, 1))),
        ("truncated.mp4", bad_nested),
    ]
    for label, buf in buffers:
        try:
            phase, gop = validate_stss_gop(buf, expected_gop=GOP_FRAMES)
            print(f"{label:16s} PASS phase={phase} gop={gop}")
        except GopValidationError as exc:
            print(f"{label:16s} REJECT {exc}")
        # end try
    # end for

    print("\nChallenge 4: Startup guard shift and conservative ambiguity policy")
    t_local = 0.5
    fire_n0 = check_startup_guard(t_local, offset_s=0.0, observed_relative=False)
    fire_n1_abs = check_startup_guard(t_local, offset_s=GOP_S, observed_relative=False)
    fire_n1_obs = check_startup_guard(t_local, offset_s=GOP_S, observed_relative=True)
    print(f"n0_abs_fires={fire_n0}, n1_abs_fires={fire_n1_abs} (at {GOP_S + t_local:.3f}s), n1_obs_fires={fire_n1_obs}")

    for label, pts_raw, eof_s, lat_s in (
        ("ambig_open", None, None, 3.9),
        ("fallback_eof", None, 8.8, 8.9),
        ("pts_confirmed", 248.0, 8.8, 8.9),
    ):
        raw_n, src, is_ambig = estimate_gop_n(pts_raw, eof_s, lat_s)
        applied_n = apply_conservative_offset(raw_n, src, is_ambig)
        print(f"pre_emit_{label:13s} raw_n={raw_n} src={src} ambig={is_ambig} applied_n={applied_n}")
    # end for
# end def


if __name__ == "__main__":
    main()
# end if
```

Run it:

```bash
python3 rtsp_gop_clock_example.py
```

Output:

```text
Challenge 1: Keyframe grid and event-window shift
fps=30, gop_frames=250, gop_s=8.333
true_event_s=60.000, window=[58.000, 65.000]
naive_N1_s=51.667, drift_s=-8.333, in_window=False

Challenge 2: Six diagnostic reconnect scenarios (raw CAP_PROP_PTS in FPS units)
warm_n0          true_n=0 pts=0 (0.000s)     eof=None  est_n=0 src=open_latency             ambig=False naive_err= +0.000 lat_err= +0.000 est_err= +0.000
normal_n1        true_n=1 pts=248 (8.267s)   eof=8.8   est_n=1 src=pts                      ambig=False naive_err= -8.333 lat_err= +0.000 est_err= +0.000
cold_start_n1    true_n=1 pts=248 (8.267s)   eof=None  est_n=1 src=pts                      ambig=False naive_err= -8.333 lat_err= +8.333 est_err= +0.000
rejoin_n2        true_n=2 pts=498 (16.600s)  eof=17.1  est_n=2 src=pts                      ambig=False naive_err=-16.667 lat_err= +0.000 est_err= +0.000
missing_pts_mid  true_n=0 pts=None           eof=None  est_n=0 src=open_latency             ambig=True  naive_err= +0.000 lat_err= +0.000 est_err= +0.000
stale_eof_huge   true_n=0 pts=None           eof=600.0 est_n=0 src=eof_elapsed_out_of_range ambig=True  naive_err= +0.000 lat_err= +0.000 est_err= +0.000

Challenge 2: Raw PTS mistakenly treated as seconds (fps=1.0, gop_s=250/30)
raw_248_as_sec   est_n= 0 src=pts_off_grid ambig=True  grid_res_s=2.000 error_vs_N1_s=-8.333
raw_250_as_sec   est_n=30 src=pts          ambig=False grid_res_s=0.000 error_vs_N1_s=+241.667

Challenge 2b: 50 synthetic reconnect sessions (seed=20260929)
n_distribution={0: 15, 1: 29, 2: 6}
naive_wrong=35/50, latency_wrong=5/50, pts_grid_wrong=0/50
pts_grid_max_origin_residual_s=0.000

Challenge 3: Mixed-GOP hazards and nested stss validation
mixed_gop90_delay true_origin_s=3.000 naive_err_s=-3.000 lat_err_s=+5.333 policy_applied_n=0 policy_ambig=True policy_err_s=-3.000
gop90_frame_1260_s=42.000, target_5x_gop250_s=41.667, delta_s=0.333, est_n=5, src=pts, ambig=False
valid_250.mp4    PASS phase=1 gop=250
mixed_90.mp4     REJECT GOP mismatch: 90 != 250
single_sync.mp4  REJECT cannot verify interval from <2 sync samples
top_level.mp4    REJECT unexpected stss box outside sample table: ()
truncated.mp4    REJECT box b'stss' exceeds parent bounds

Challenge 4: Startup guard shift and conservative ambiguity policy
n0_abs_fires=False, n1_abs_fires=True (at 8.833s), n1_obs_fires=False
pre_emit_ambig_open    raw_n=0 src=open_latency ambig=True applied_n=0
pre_emit_fallback_eof  raw_n=1 src=eof_elapsed ambig=False applied_n=0
pre_emit_pts_confirmed raw_n=1 src=pts ambig=False applied_n=1
```

## Resources

- **Figures script** — [script for the cover and comparison chart](https://github.com/youngunghan/scitechblog/blob/master/tools/figures/rtsp_gop_clock.py)
- **ISO BMFF specification** — ISO/IEC 14496-12 (Sync Sample Box, `stss`, defining FullBox version/flags `0` and 1-based random-access sample numbers)
- **RTSP protocol** — Schulzrinne, Rao, and Lanphier, *Real Time Streaming Protocol (RTSP)* ([RFC 2326](https://datatracker.ietf.org/doc/html/rfc2326)) and Schulzrinne et al., *RTSP 2.0* ([RFC 7826](https://datatracker.ietf.org/doc/html/rfc7826))
- **OpenCV capture properties** — `cv2.CAP_PROP_PTS` (enum `71` in OpenCV 4.13, read-only, FFmpeg backend only, FPS time base) and `cv2.CAP_PROP_POS_MSEC` in [OpenCV VideoCapture](https://docs.opencv.org/4.x/d4/d15/group__videoio__flags__base.html)
