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

> **Update (2026-12).** This post presented a fixed `ylim` as the cure for an unstable y-axis. The scrambled axis comes from scores that are read as strings, and the cure is to drop any non-data row and convert them with `pd.to_numeric`. The listing also always skipped the first row under the header, which drops a result when that row is data.
{: .prompt-info }

## Project Structure

```plaintext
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

## The Challenge

When dealing with multiple scale experiments:
1. Each scale folder contains multiple CSV files with detection results
2. Need to compare performance across different scales
3. Visualization issues with y-axis stability
4. Data type inconsistencies affecting plot reliability

Here, a y-axis with its tick labels out of order is a data type problem (the last item), not a range problem. A text cell in the `acc` column, such as a units label in a row under the header, can make `pd.read_csv` read the column as strings, as in the example below. `plt.bar` then treats the values as **categories**. It puts each new string at the next position (0, 1, 2, ...), so the bar heights are those positions, not your numbers, and the tick labels are the strings in the order they first appear.

A small reproduction with made-up numbers (Matplotlib 3.11.0, pandas 3.0.3):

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

Adding `ax_str.set_ylim(0, 100)` does not repair the left chart: the heights are still 0, 1, 2 and 3. The fix is to drop the non-data row and convert the column before plotting. Matplotlib does log a hint (`Using categorical units to plot a list of strings that are all parsable as floats or dates`), but at the `INFO` level, which Python's default logging settings do not show.

## Solution Implementation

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
        scale = float(match.group(1))
        csv_files = sorted(glob.glob(os.path.join(folder, "output", "*.csv")))
        
        if csv_files:
            df = pd.read_csv(csv_files[0])
            scale_results.append({
                'scale': scale,
                'data': df
            })
    
    return sorted(scale_results, key=lambda x: x['scale'])
```

### 2. Visualization with Stable Y-axis

```python
def plot_scale_comparison(scale_results, methods):
    if not scale_results:
        raise ValueError("scale_results must contain at least one experiment")
    if not methods:
        raise ValueError("methods must contain at least one label")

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
        if accuracies.isna().any():
            bad_rows = accuracies.index[accuracies.isna()].tolist()
            raise ValueError(f"Scale {scale}: invalid accuracy values at rows {bad_rows}")
        
        x_pos = x - (0.4 - width/2) + (idx * width)
        plt.bar(x_pos, accuracies, width, 
               label=f'Scale {scale}', 
               color=colors[idx], 
               alpha=0.7)
    
    plt.xlabel('Methods', fontsize=12)
    plt.ylabel('Accuracy (%)', fontsize=12)
    plt.title('Model Performance Across Different Scales')
    plt.xticks(x, methods, rotation=45)
    plt.legend(loc='upper left', bbox_to_anchor=(1.05, 1))
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.tight_layout()
```

To run it, give one label per method row, in file order, and save the figure. The listing does not read the method names, so every CSV must list the methods in the same order:

```python
methods = ["Method A", "Method B", "Method C", "Method D"]
scale_results = load_scale_results("32shot_fewshot")
plot_scale_comparison(scale_results, methods)
plt.savefig("scale_comparison.png", dpi=150)
```

## Key Learnings

1. **Data Type Consistency**
   - Drop non-data rows, then convert string data with `pd.to_numeric()`; this is what fixes an out-of-order axis
   - Treat missing or malformed measurements as an input error; do not silently turn them into a real score of zero

2. **Plot Stability**
   - Set a fixed, explicit y-axis range that is identical across charts, so they can be compared
   - Use consistent color schemes
   - Proper layout management

3. **Best Practices**
   - Ensure data types are numeric before visualization
   - Then use a fixed, explicit y-axis range (it works whether `plt.ylim()` is called before or after plotting), identical across every chart you want to compare
   - Apply `tight_layout()` for better spacing

### A note on the object-oriented API

The pyplot calls above are fine, but for anything beyond a quick script the
object-oriented Matplotlib API is the cleaner general style. Create the figure
and axes explicitly, then operate on the `ax` object — the fixed y-axis range
stays just as explicit (this fragment reuses the names from the function above):

```python
fig, ax = plt.subplots(figsize=(15, 8))
ax.set_ylim(0, 100)  # fixed, explicit range — identical across charts

ax.bar(x_pos, accuracies, width, label=f'Scale {scale}', alpha=0.7)
ax.set_xlabel('Methods', fontsize=12)
ax.set_ylabel('Accuracy (%)', fontsize=12)
```
