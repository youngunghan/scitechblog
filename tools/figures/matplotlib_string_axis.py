"""Before/after figure for the Matplotlib y-axis post: the same CSV column plotted
as strings and after pd.to_numeric. The numbers are made up.

The plotting calls are the reproduction shown in the post; the backend and the output path differ.
Tested with Matplotlib 3.11.0 and pandas 3.0.3.
Run from the repo root: python tools/figures/matplotlib_string_axis.py
"""
import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image

OUT = "assets/img/posts/matplotlib-yaxis/string-axis.webp"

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

os.makedirs(os.path.dirname(OUT), exist_ok=True)
buffer = io.BytesIO()
fig.savefig(buffer, format="png", dpi=200, facecolor="white")
buffer.seek(0)
Image.open(buffer).convert("RGB").save(OUT, format="WEBP", quality=85, method=6)
