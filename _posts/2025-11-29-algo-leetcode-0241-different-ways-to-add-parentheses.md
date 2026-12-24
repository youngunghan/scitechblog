---
title: "[LeetCode] 241. Different Ways to Add Parentheses"
date: 2025-11-29 05:17:21 +0900
categories: ['Algorithm', 'LeetCode']
tags: ['Algorithm', 'LeetCode', 'Medium', 'Divide and Conquer', 'Recursion', 'Memoization']
description: "Solution for LeetCode 241: Different Ways to Add Parentheses"
image:
  path: assets/img/posts/algo/leetcode_new.png
  alt: "[LeetCode] 241. Different Ways to Add Parentheses"
author: seoultech
math: true
---

> **Update (2026-12).** The complexity section said that $O(C_n)$ is not a tight bound on raw operations. With memoization and no repeated substrings it is tight: the number of left/right combinations is $\Theta(C_n)$.
{: .prompt-info }

## Problem

> [LeetCode 241. Different Ways to Add Parentheses](https://leetcode.com/problems/different-ways-to-add-parentheses/)

Given a string like `"2*3-4*5"`, return all possible results from different ways to add parentheses.

```
Input: "2-1-1"
Output: [0, 2]

((2-1)-1) = 0
(2-(1-1)) = 2
```

---

## Initial Thought (Failed)

I initially tried to generate all possible parenthesis combinations and evaluate each one.

**Problem**: How do you even enumerate all parenthesis patterns? Parsing nested parentheses is complex.

---

## Key Insight

Instead of thinking "where do I put parentheses?", I realized:

> **Every operator can be the "last" operation to compute.**

For `2*3-4*5`:
- If `-` is computed last: `(2*3) - (4*5)`
- If first `*` is last: `2 * (3-4*5)`

This is **Divide and Conquer**: split at each operator, solve recursively, combine results.

---

## Step-by-Step: `"2-1-1"`

### Table: Splits

Rows ① and ③ are the two splits of the same call on `"2-1-1"`.

| Step | Input | Split | Left | Right | Result |
|------|-------|-------|------|-------|--------|
| ① | `"2-1-1"` | 1st `-` | `"2"` | `"1-1"` | `2 - 0 = 2` |
| ② | `"1-1"` | `-` | `"1"` | `"1"` | `[0]` |
| ③ | `"2-1-1"` | 2nd `-` | `"2-1"` | `"1"` | `1 - 1 = 0` |
| ④ | `"2-1"` | `-` | `"2"` | `"1"` | `[1]` |

### Figure: Recursive Tree

```
                "2-1-1"
               /       \
        ①split@1      ③split@2
            |              |
     "2" - "1-1"      "2-1" - "1"
      |      |          |      |
     [2]    ②          ④     [1]
            |           |
        [1]-[1]     [2]-[1]
           ↓           ↓
         [0]         [1]
          ↓           ↓
       2-0=2       1-1=0
          ↓           ↓
        [2]         [0]

Final: [2, 0]
```

The algorithm produces results in evaluation order (`[2, 0]`), and LeetCode accepts the results in any order.

---

## Solution

```python
from typing import List
from functools import lru_cache

class Solution:
    def diffWaysToCompute(self, expression: str) -> List[int]:
        
        @lru_cache(maxsize=None)
        def compute(exp: str) -> tuple[int, ...]:
            # Base case: just a number
            if exp.isdigit():
                return (int(exp),)
            # end if
            
            result: list[int] = []
            
            # Try each operator as the "last" operation
            for i, char in enumerate(exp):
                if char in '-+*':
                    left_results = compute(exp[:i])
                    right_results = compute(exp[i + 1:])
                    
                    for left in left_results:
                        for right in right_results:
                            if char == '+':
                                result.append(left + right)
                            elif char == '-':
                                result.append(left - right)
                            else:
                                result.append(left * right)
                            # end if
                        # end for
                    # end for
                # end if
            # end for
            
            return tuple(result)
        # end def
        
        return list(compute(expression))
    # end def
```

---

## Complexity

### Time: $\Theta(C_n)$ - Catalan Number (output-sensitive)

This is an **output-sensitive** problem: the number of results we must produce is itself the number of ways to parenthesize $n$ operators, which grows like the Catalan number $C_n$. Here $n$ is the number of operators.

$$C_n = \frac{1}{n+1} \binom{2n}{n}$$

With memoization and no repeated substrings, each substring is solved once. A substring with $k$ operators forms $C_k$ left/right combinations, and there are $n-k+1$ such substrings, so the code forms $\sum_{k=1}^{n} (n-k+1)\,C_k$ combinations in total.

| Operators $n$ | $C_n$ | Combinations | Combinations / $C_n$ |
|---------------|-------|--------------|----------------------|
| 1 | 1 | 1 | 1.00 |
| 2 | 2 | 4 | 2.00 |
| 3 | 5 | 12 | 2.40 |
| 4 | 14 | 34 | 2.43 |
| 5 | 42 | 98 | 2.33 |
| 10 | 16,796 | 33,604 | 2.00 |
| 20 | about $6.56 \times 10^9$ | about $1.23 \times 10^{10}$ | 1.88 |
| 200 | about $5.12 \times 10^{116}$ | about $9.15 \times 10^{116}$ | 1.79 |

The ratio stays small because $C_{k+1}/C_k = 2(2k+1)/(k+2)$ approaches 4, so the shorter substrings together add only a constant factor. The number of combinations is therefore $\Theta(C_n)$.

### Space: $O(C_n)$

---

## Key Takeaways

| Lesson | Description |
|--------|-------------|
| **Think about the last operation** | "Which operator is computed last?" |
| **Divide and Conquer** | Split → Recurse → Combine |
| **Memoization** | Cache repeated subexpressions |
