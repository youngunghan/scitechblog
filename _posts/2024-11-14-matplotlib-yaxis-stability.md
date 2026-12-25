---
title: "Fixing Unstable Y-axis Range in Matplotlib Multi-scale Data Visualization"
description: "Why a Matplotlib bar chart of CSV scores can show an out-of-order y-axis (the values are strings), and how to compare multi-scale results on one fixed range."
date: 2024-11-14 00:00:00 +0900
categories: [Python, Data Visualization]
tags: [python, matplotlib, pyplot, data-visualization, pandas]
author: seoultech
image:
  path: assets/img/posts/matplotlib-yaxis/y-axis_stability.png
  alt: Accuracy bar chart whose y-axis labels are out of order
---

## Introduction

A bar chart that compares detection results across experiment scales can come out with its y-axis tick labels out of order. This post shows why that happens with scores read from CSV files, and how to compare multi-scale results on one fixed range.

> **Update (2026-12).** This post presented a fixed `ylim` as the cure for an unstable y-axis. The scrambled axis comes from scores that are read as strings, and the cure is to drop any non-data row and convert them with `pd.to_numeric`. The listing also always skipped the first row under the header, which drops a result when that row is data.
{: .prompt-info }

## The Problem

The project keeps one folder per scale:

```text
32shot_fewshot/
├── 32shot_fewshot_origin_circle_scale_3.0/
│   ├── output/
│   │   ├── detection_results_2024_11_06_08_05_57.csv
│   │   ├── detection_results_2024_11_07_06_49_11.csv
│   │   └── ...
│   ├── train/
│   ├── val/
│   └── model_checkpoints/
├── 32shot_fewshot_origin_circle_scale_3.1/
└── ...
```

When dealing with multiple scale experiments:
1. Each scale folder contains multiple CSV files with detection results
2. Need to compare performance across different scales
3. Visualization issues with y-axis stability
4. Data type inconsistencies affecting plot reliability

- **Expected:** bar heights that equal the accuracy values, on a numeric y-axis.
- **Actual:** the tick labels are out of order; in the reproduction below they read 50.0, 68.7, 51.1, 62.5 from bottom to top.
- **Reproduction:** run the script below.
- **Environment:** Python 3.13.12 on Linux, Matplotlib 3.11.0, pandas 3.0.3.

A small reproduction with made-up numbers:

```python
import io

import matplotlib.pyplot as plt
import pandas as pd

# Made-up numbers. The units row under the header makes "acc" a string column.
csv_text = """method,acc
-,percent
A,50.0
B,68.7
C,51.1
D,62.5
"""
df = pd.read_csv(io.StringIO(csv_text)).iloc[1:]  # skip the units row

plt.rcParams["font.size"] = 13
fig, (ax_str, ax_num) = plt.subplots(1, 2, figsize=(7, 3.5), layout="constrained")

bars = ax_str.bar(df["method"], df["acc"], color="#eb6834")  # strings
ax_str.bar_label(bars, labels=[f"{bar.get_height():g}" for bar in bars])
ax_str.set_title("String values")
ax_str.margins(y=0.12)

numbers = pd.to_numeric(df["acc"])
bars = ax_num.bar(df["method"], numbers, color="#2a78d6")  # numbers
ax_num.bar_label(bars, labels=[f"{bar.get_height():g}" for bar in bars])
ax_num.set_title("After pd.to_numeric")
ax_num.margins(y=0.12)

fig.savefig("string-axis.png", dpi=200, facecolor="white")
```

![Two bar charts of the same four values: plotted as strings the y-axis reads 50.0, 68.7, 51.1, 62.5 from bottom to top, and after pd.to_numeric it is a normal numeric axis](/assets/img/posts/matplotlib-yaxis/string-axis.png){: width="700" height="350" }
_The number above each bar is its height. Left: strings become categories. Right: the same values after `pd.to_numeric`._

## Root Cause Analysis

Here, a y-axis with its tick labels out of order is a data type problem (data type inconsistencies, the last item in the list above), not a range problem. A text cell in the `acc` column, such as a units label in a row under the header, can make `pd.read_csv` read the column as strings, as in the example above. `plt.bar` then treats the values as **categories**. It puts each new string at the next position (0, 1, 2, ...), so the bar heights are those positions, not your numbers, and the tick labels are the strings in the order they first appear. Matplotlib's FAQ names strings in place of numbers as one common cause of [ticks that are out of order](https://matplotlib.org/stable/users/faq.html#why-do-i-have-so-many-ticks-and-or-why-are-they-out-of-order).

Adding `ax_str.set_ylim(0, 100)` does not repair the left chart: the heights are still 0, 1, 2 and 3. The fix is to drop the non-data row and convert the column before plotting. Matplotlib does log a hint (`Using categorical units to plot a list of strings that are all parsable as floats or dates`), but at the `INFO` level, which Python's default logging settings do not show.

## The Solution

In the reproduction above, [`pd.to_numeric`](https://pandas.pydata.org/docs/reference/api/pandas.to_numeric.html) converts the column before it is plotted:

```python
import matplotlib.pyplot as plt
import pandas as pd

# df: the data frame of the reproduction above
fig, (ax_before, ax_after) = plt.subplots(1, 2)

# Before: the strings become categories
ax_before.bar(df["method"], df["acc"])

# After: the numbers give a numeric axis
ax_after.bar(df["method"], pd.to_numeric(df["acc"]))
```

The listings below convert the scores from the first CSV in each scale folder that has one, and use a fixed 0–100 y-axis.

### 1. Data Loading and Processing

```python
import os
import glob
import re

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt


def load_scale_results(base_path):
    """
    Load first detection results from each scale folder
    """
    scale_results = []
    # glob returns paths in arbitrary order, so sort for reproducibility
    scale_folders = sorted(glob.glob(os.path.join(base_path, "*scale*")))
    
    for folder in scale_folders:
        match = re.search(r'scale_(\d+\.\d+)', folder)
        if match is None:
            continue
        # end if
        scale = float(match.group(1))
        csv_files = sorted(glob.glob(os.path.join(folder, "output", "*.csv")))
        
        if csv_files:
            df = pd.read_csv(csv_files[0])
            scale_results.append({
                'scale': scale,
                'data': df
            })
        # end if
    # end for
    
    return sorted(scale_results, key=lambda x: x['scale'])
# end def
```

### 2. Visualization with Stable Y-axis

```python
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def plot_scale_comparison(scale_results, methods):
    if not scale_results:
        raise ValueError("scale_results must contain at least one experiment")
    # end if
    if not methods:
        raise ValueError("methods must contain at least one label")
    # end if

    plt.figure(figsize=(15, 8))
    
    # One range for every chart, so charts can be compared (before or after plotting).
    # This does not fix string data; the pd.to_numeric call below does.
    plt.ylim(0, 100)
    
    colors = plt.cm.rainbow(np.linspace(0, 1, len(scale_results)))
    x = np.arange(len(methods))
    width = 0.8 / len(scale_results)
    
    for idx, data in enumerate(scale_results):
        scale = data['scale']
        # Convert explicitly, then reject missing/non-numeric measurements.
        # Replacing them with 0 would fabricate a real zero-accuracy result.
        # One row per method. If a units row follows the header, use this instead:
        # accuracy_cells = data['data']['acc'].iloc[1:1 + len(methods)]
        accuracy_cells = data['data']['acc'].iloc[:len(methods)]
        accuracies = pd.to_numeric(accuracy_cells, errors="coerce")
        if len(accuracies) != len(methods):
            raise ValueError(
                f"Scale {scale}: expected {len(methods)} accuracy rows, "
                f"found {len(accuracies)}"
            )
        # end if
        if accuracies.isna().any():
            bad_rows = accuracies.index[accuracies.isna()].tolist()
            raise ValueError(f"Scale {scale}: invalid accuracy values at rows {bad_rows}")
        # end if
        
        x_pos = x - (0.4 - width/2) + (idx * width)
        plt.bar(x_pos, accuracies, width, 
               label=f'Scale {scale}', 
               color=colors[idx], 
               alpha=0.7)
    # end for
    
    plt.xlabel('Methods', fontsize=12)
    plt.ylabel('Accuracy (%)', fontsize=12)
    plt.title('Model Performance Across Different Scales')
    plt.xticks(x, methods, rotation=45)
    plt.legend(loc='upper left', bbox_to_anchor=(1.05, 1))
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.tight_layout()
# end def
```

To run it, give one label per method row, in file order, and save the figure. The listing does not read the method names, so every CSV must list the methods in the same order:

```python
import matplotlib.pyplot as plt

# load_scale_results and plot_scale_comparison: the two listings above
methods = ["Method A", "Method B", "Method C", "Method D"]
scale_results = load_scale_results("32shot_fewshot")
plot_scale_comparison(scale_results, methods)
plt.savefig("scale_comparison.png", dpi=150)
```

Use a consistent color scheme across charts. `plt.tight_layout()` [adjusts the subplot to fit the figure area](https://matplotlib.org/stable/users/explain/axes/tight_layout_guide.html).

### A note on the object-oriented API

The pyplot calls above are fine, but Matplotlib's quick start guide suggests the
[object-oriented style](https://matplotlib.org/stable/users/explain/quick_start.html#coding-styles),
particularly for complicated plots and for functions and scripts that are meant
to be reused. Create the figure and axes explicitly, then operate on the `ax`
object — the fixed y-axis range stays just as explicit (this fragment reuses the
names from the function above):

```python
import matplotlib.pyplot as plt

# x_pos, accuracies, width, scale: the names inside the loop of plot_scale_comparison
fig, ax = plt.subplots(figsize=(15, 8))
ax.set_ylim(0, 100)  # fixed, explicit range — identical across charts

ax.bar(x_pos, accuracies, width, label=f'Scale {scale}', alpha=0.7)
ax.set_xlabel('Methods', fontsize=12)
ax.set_ylabel('Accuracy (%)', fontsize=12)
```

**Lesson:** Convert the values to numbers before plotting; a fixed y-axis range does not repair string data.

## Conclusion

**Key Takeaways:**

1. An out-of-order y-axis here comes from scores read as strings: drop the non-data row and convert the column with `pd.to_numeric()`.
2. Treat a missing or malformed measurement as an input error, not as a real score of zero.
3. To compare charts, set one explicit y-axis range and use it in every chart; `plt.ylim()` works before or after plotting.
4. Use a consistent color scheme across charts, and call `plt.tight_layout()` to adjust the spacing.
