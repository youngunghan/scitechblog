---
title: "[LeetCode] 678. Valid Parenthesis String"
date: 2025-09-26 08:08:26 +0900
categories: ['Algorithm', 'LeetCode']
tags: ['Algorithm', 'LeetCode', 'Medium', 'Greedy', 'String']
description: "Solution for LeetCode 678: Valid Parenthesis String"
image:
  path: assets/img/posts/algo/leetcode_new.png
  alt: "[LeetCode] 678. Valid Parenthesis String"
author: seoultech
math: true
mermaid: true
---

> **Update (2026-12).** An earlier version listed the stack idea as a failed approach. A plain stack of `(` forgets where the stars are, but two stacks of indices solve the problem in $O(N)$ time. The post now also says why tracking a range is enough.
{: .prompt-info }

## Problem

> [LeetCode 678. Valid Parenthesis String](https://leetcode.com/problems/valid-parenthesis-string/)

Given a string containing `(`, `)`, and `*`, determine if it's valid. The `*` can be treated as `(`, `)`, or empty.

```
Input: s = "(*)"
Output: true
```

---

## Initial Thought

Use **Recursion** (DFS) for every `*`.
- When `*` is met, branch into 3 cases: `(`, `)`, or `''` (empty).
- **Complexity**: $3^K$ where $K$ is the number of asterisks.
- This is exponential and will TLE for $N=100$.

How about a **Stack**?
- A plain stack of `(` forgets where the stars are, but two stacks of indices, one for `(` and one for `*`, solve it in $O(N)$ time and $O(N)$ space.
- Tracking a range needs only $O(1)$ space.

---

## Key Insight

Instead of tracking the *exact* number of open parentheses, we should track the **possible range** of open parentheses count: `[min_open, max_open]`.

- `(`: Increments both min and max.
- `)`: Decrements both min and max.
- `*`:
    - Can act as `)`: Decrement min.
    - Can act as `(`: Increment max.
    - Can act as empty: The count does not change, and the old values stay inside the new range.

Why a range is enough: every open count between `min_open` and `max_open` is reachable. `(` and `)` shift the whole interval, and `*` widens it by one on each side without leaving a gap. A count below 0 is not allowed, so we clamp `min_open` at 0. If `min_open == 0` at the end, one assignment of the stars closes everything.

---

## Step-by-Step Analysis

`s = "(*)"`

```mermaid
graph TD
    S1["Start: min=0, max=0"] --> C1["Char: '('"]
    C1 --> S2["min=1, max=1"]
    
    S2 --> C2["Char: '*'"]
    C2 --> S3["Range Expansion: <br> min = 1-1 = 0 <br> max = 1+1 = 2 <br> Range: [0, 2]"]
    
    S3 --> C3["Char: ')'"]
    C3 --> S4["min = 0-1 = -1 -> 0 (clamped) <br> max = 2-1 = 1 <br> Range: [0, 1]"]
    
    S4 --> F{"Valid if min == 0?"}
    F --> Success[True]
    style Success fill:#90EE90
```

1.  If `max < 0`: Too many closing parentheses. Fail.
2.  If `min < 0`: Force it to 0 (we can't have negative open count, `*` treated as `)` was too aggressive, treat as empty instead).
3.  End: Check if `min == 0` (can we close everything?).

---

## Solution

```python
class Solution:
    def checkValidString(self, s: str) -> bool:
        min_open = 0
        max_open = 0
        
        for char in s:
            if char == '(':
                min_open += 1
                max_open += 1
            elif char == ')':
                min_open -= 1
                max_open -= 1
            else:  # char == '*'
                min_open -= 1  # Treat as ')'
                max_open += 1  # Treat as '('
            # end if
            
            if max_open < 0:
                return False  # Too many ')'
            
            min_open = max(min_open, 0)  # Can't drop below 0
        # end for
        
        return min_open == 0
    # end def
```

---

## Complexity

- **Time Complexity**: $O(N)$
    - Single pass through string.
- **Space Complexity**: $O(1)$
    - Only variables.

---

## Key Takeaways

| Point | Description |
|-------|-------------|
| **Range Tracking** | Handling uncertainty (`*`) by maintaining intervals |
| **Clamp** | `min_open` logic prevents invalid states (negative open count) |
