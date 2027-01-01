---
title: "[Troubleshooting] Fixing Broken LaTeX Rendering in Jekyll Chirpy"
date: 2025-12-01 16:30:00 +0900
categories: [Development, Jekyll]
tags: [jekyll, chirpy, latex, python, troubleshooting]
description: "Resolving the issue where MathJax formulas display as raw text by automating the front matter configuration."
image:
  path: assets/img/posts/troubleshooting/latex_thumbnail.webp
  alt: "Raw LaTeX source with dollar signs on the left, typeset formulas on the right, and math: true in the front matter"
author: seoultech
math: true
---

## Introduction

After migrating my algorithm posts to Jekyll Chirpy, I noticed a glaring issue. Complex mathematical formulas, which are essential for explaining time complexity like $O(N \log N)$ or recurrence relations, were displaying as **raw text**.

Instead of a beautifully rendered formula, I saw:
`$O(N \log N)$`

This post documents why this happened and how I automated the fix across my posts with a Python script.

> **Environment:** this post gives no versions for the original incident. This blog's pinned GitHub Pages build today is Jekyll 4.4 · jekyll-theme-chirpy 7.4 · Ruby 3.3 on GitHub's `ubuntu-latest` runner. MathJax is loaded by the Chirpy theme, gated on the post's `math: true` flag.
{: .prompt-info }

> **Update (2026-12).** The script first shown here treated every `$` as math, so it also switched MathJax on for posts whose dollar signs were only variables in code. It is replaced below by the current version, which skips ordinary fenced code blocks and ordinary single-line code spans, and has a `--check` mode.
{: .prompt-info }

## The Problem

I use LaTeX syntax (wrapped in `$`) for mathematical expressions in my Markdown files. 
For example:

```markdown
The time complexity is $O(N \log N)$.
```

I expected the theme to automatically render this using **MathJax** or **KaTeX**. However, it rendered literally as `$O(N \log N)$`.

- **Expected:** the formula renders.
- **Actual:** it shows as the raw `$O(N \log N)$`.
- **Reproduction:** put the Markdown line shown above in a post without `math: true`.
- **Environment:** see the Environment note in the Introduction.

## Root Cause Analysis

The Jekyll Chirpy theme is optimized for performance. To avoid loading heavy JavaScript libraries like MathJax on every page, it only loads them [**on demand**](https://chirpy.cotes.page/posts/write-a-new-post/#mathematics).

The trigger for loading MathJax is a specific variable in the **Front Matter**:

```yaml
---
title: "My Post"
math: true  # <--- This was missing!
---
```

Since my migrated posts didn't have this line, the theme assumed they were plain text posts and didn't load the math rendering engine. With no MathJax present to scan the page, the `$...$` delimiters were passed straight through to the HTML and shown verbatim — exactly the raw text I saw.

## The Solution

The manual fix is simple: add `math: true` to the front matter of every post containing math.

```yaml
# Before
---
title: "My Post"
---

# After
---
title: "My Post"
math: true
---
```

However, I have dozens of algorithm posts. Doing this manually is tedious and error-prone.

### Automation with Python

I wrote a Python script to:
1.  Scan all Markdown files in `_posts/`.
2.  Remove ordinary fenced code blocks and ordinary single-line code spans from the text it examines.
3.  Look for math delimiters (`$...$`, `$$...$$`, `\(`, `\[`) in what is left.
4.  Add `math: true` to the front matter of posts where it finds math but no `math: true` line that it recognizes.

My first version treated every `$` as math, so shell variables in code blocks switched MathJax on. The listing below carries this blog's `# end …` block markers, while the repository's `enable_math.py` does not. Here is the current [`enable_math.py`](https://github.com/youngunghan/scitechblog/blob/master/enable_math.py):

{% raw %}
```python
#!/usr/bin/env python3
"""Enable MathJax only for posts containing math outside code spans/blocks."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


FRONT_MATTER_RE = re.compile(
    r"\A---[ \t]*\r?\n(?P<front>.*?)(?P<closing>^---[ \t]*\r?$)",
    re.DOTALL | re.MULTILINE,
)
INLINE_MATH_RE = re.compile(
    r"(?<![\\$])\$(?![\s$])(?:\\.|[^$\n])+?(?<![\s\\])\$(?!\$)"
)
DISPLAY_MATH_RE = re.compile(r"(?<!\\)\$\$.+?(?<!\\)\$\$", re.DOTALL)


def strip_inline_code(line: str) -> str:
    """Remove Markdown code spans while preserving surrounding prose."""
    output: list[str] = []
    index = 0

    while index < len(line):
        if line[index] != "`":
            output.append(line[index])
            index += 1
            continue
        # end if

        delimiter_end = index
        while delimiter_end < len(line) and line[delimiter_end] == "`":
            delimiter_end += 1
        # end while
        delimiter = line[index:delimiter_end]
        closing = line.find(delimiter, delimiter_end)

        if closing == -1:
            break
        # end if
        index = closing + len(delimiter)
    # end while

    return "".join(output)
# end def


def prose_without_code(markdown: str) -> str:
    """Return Markdown prose with fenced and inline code removed."""
    output: list[str] = []
    fence_char: str | None = None
    fence_length = 0

    for line in markdown.splitlines(keepends=True):
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line)

        if fence_char is None and marker:
            fence_char = marker.group(1)[0]
            fence_length = len(marker.group(1))
            continue
        # end if

        if fence_char is not None:
            closing = rf" {{0,3}}{re.escape(fence_char)}{{{fence_length},}}[ \t]*(?:\r?\n)?$"
            if re.match(closing, line):
                fence_char = None
                fence_length = 0
            # end if
            continue
        # end if

        output.append(strip_inline_code(line))
    # end for

    return "".join(output)
# end def


def contains_math(markdown: str) -> bool:
    prose = prose_without_code(markdown)
    return bool(
        "\\(" in prose
        or "\\[" in prose
        or DISPLAY_MATH_RE.search(prose)
        or INLINE_MATH_RE.search(prose)
    )
# end def


def enable_math(path: Path, *, check: bool = False) -> bool:
    content = path.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(content)

    if match is None:
        print(f"Skipping {path}: no complete YAML front matter")
        return False
    # end if

    if re.search(r"(?m)^\s*math:\s*true(?:\s*#.*)?$", match.group("front")):
        return False
    # end if

    if not contains_math(content[match.end() :]):
        return False
    # end if

    if check:
        print(f"Needs math: true: {path}")
        return True
    # end if

    insert_at = match.start("closing")
    path.write_text(content[:insert_at] + "math: true\n" + content[insert_at:], encoding="utf-8")
    print(f"Enabled math in {path}")
    return True
# end def


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--posts-dir", type=Path, default=Path("_posts"))
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report posts that need math enabled without modifying them.",
    )
    args = parser.parse_args()

    changed = sum(enable_math(path, check=args.check) for path in sorted(args.posts_dir.glob("*.md")))
    return 1 if args.check and changed else 0
# end def


if __name__ == "__main__":
    raise SystemExit(main())
# end if
```
{% endraw %}

Run `python3 enable_math.py --check` first. It lists the posts where the script finds math but no `math: true` line that it recognizes, writes nothing, and exits with code 1 if there are any. If a listed post already has a `math` key, for example `math: false` or `math: true` with spaces after it, edit that line by hand before the real run: the script would add a second `math` key instead of changing it. After a real run, read `git diff` before you commit: the script only matches patterns, so it can take code for math. It can also miss a formula, and a post whose formulas it misses does not appear in the diff. It can take code for math when a fence is indented by four or more spaces (for example inside a list) or sits inside a blockquote, or when inline code runs over more than one line. A backtick that is escaped or has no partner on its line can cause both errors.

### Result

The first version of the script added `math: true` to 13 posts, including:
- `[BOJ] 11401. Binomial Coefficient 3` (Heavy math content)
- `[BOJ] 1920. Finding a Number` (Time complexity analysis)

Three of the 13 had no math: their only dollar signs were in code.

Now, $O(N \log N)$ renders perfectly!

**Lesson:** Add `math: true` to the front matter of every post containing math; if a script does it, run `--check` first and read `git diff` before you commit.

## Conclusion

**Key Takeaways:**

If your LaTeX formulas aren't rendering in Jekyll Chirpy:
1.  Check if `math: true` is in your Front Matter.
2.  Don't waste time editing every file manually—script it, and check the diff!

This small automation saved me a lot of repetitive work.
