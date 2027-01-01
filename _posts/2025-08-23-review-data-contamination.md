---
title: "[Paper Review] Investigating Data Contamination for Pre-training Language Models"
date: 2025-08-23 00:00:00 +0900
categories: [Paper Review, NLP]
tags: [llm, data-contamination, model-evaluation, pre-training]
description: "Review of a critical study on data contamination in LLMs, questioning whether performance gains are due to memorization of test data."
image:
  path: assets/img/posts/paper-reviews/contamination-factor.webp
  alt: Line charts of scores by contamination factor on SST-2, SQuAD, CNN/DM and MMLU, for ground-truth and text contamination
author: seoultech
---

> **Note**: This is a review of the paper **"Investigating Data Contamination for Pre-training Language Models"** ([arXiv:2401.06059](https://arxiv.org/abs/2401.06059), 2024).
>
> **Code**: Official repository at [minhaoJ2/Contamination_For_PreTraining](https://github.com/minhaoJ2/Contamination_For_PreTraining) (by first author Minhao Jiang).
>
> For a **Korean version** of this review, please visit the **[OUTTA AI Tech Blog](https://blog.outta.ai/339)**.
{: .prompt-info }

> **Update (2026-12).** The detection figure showed how much data gets flagged, not model performance; the paper's removal test and Table 5 replace it, and the claims about detectors are now narrower. On CNN And Daily Mail (CNN/DM), [ROUGE (Recall-Oriented Understudy for Gisting Evaluation)](https://aclanthology.org/W04-1013.pdf) keeps rising only under ground-truth contamination. The repetition chart is redrawn from the paper's numbers, and the paper's GPT-2-large test and standard deviations are added.
{: .prompt-info }

---

## Why I Read This Paper
With Large Language Models (LLMs) pouring out these days, you might have suspected at least once, "Is this model's performance real?" Often, benchmark scores are high, but the actual usability is poor. This paper directly investigates one of the causes: **"Data Contamination."**

What was particularly interesting was that they measured the impact by mixing contaminated data on purpose while training the model **"From Scratch."** This is a very different approach from the LLM reports, which check a finished model on the clean or contaminated part of an evaluation set. It was very impressive because it showed with clear data why we shouldn't blindly trust LLM performance evaluations.

---

## Introduction
The exceptional performance of LLMs is often attributed to model scale and data size. However, a critical question remains: **Are these models actually learning, or are they just memorizing the test data?**

This paper investigates **Data Contamination**, where evaluation data leaks into the pre-training corpus. Unlike previous studies that analyze contamination post-hoc, this research takes a **"pre-training level analysis"** approach, training GPT-2 models from scratch with controlled amounts of contamination to measure its direct impact.

## Context / Related Work
LLM reports such as those for GPT-3, PaLM, and LLaMA-2 typically check contamination **post-hoc**: they use n-gram overlap to find the clean and the contaminated evaluation samples and compare the score on such a part with the score on the full set (Llama 2 compares it with the score expected for a random sample of the same size). This paper takes the opposite direction — **training GPT-2 from scratch** with controlled contamination — which lets it measure the *causal* effect instead of guessing. It also finds signs that documents flagged by direct n-gram overlap or by Llama 2's definition are not always genuinely contaminated.

---

## Method

### 1. Two Types of Contamination
The authors distinguish between two types of contamination:
1.  **Text Contamination**: Only the input text of the evaluation samples is present in the pre-training data.
2.  **Ground-truth Contamination**: The input text, prompt, and the *correct answer* (ground truth) are all present. This is a more severe form of leakage that previous studies often overlooked.

### 2. Pre-training Level Analysis
The main experiments train GPT-2-small (124M parameters) from scratch on 1.95M documents of the Pile, 3.3B tokens (Sec. 3.1 of the paper). What varies is the corpus: the original one is compared with a text-contaminated and a ground-truth-contaminated version (Sec. 4). Each of these three models is pre-trained under three random seeds (Table 2 of the paper).

## Experiments & Findings

### 1. Impact on Performance
For generation-style tasks, **Ground-truth Contamination** tends to have a larger impact on performance than simple Text Contamination. SST-2, a classification task, goes the other way: there, Text Contamination yields the higher score. The authors' hypothesis is that text classification depends mostly on understanding the input text, so prompts and labels matter less. They might even add noise, because SST-2 inputs are short and the model is sensitive to prompt format.

SST-2 and MMLU are scored by accuracy in percent, SQuAD V1 by the F1 score of the token overlap between the model's answer and the ground truth (GT), and CNN And Daily Mail in the table below by ROUGE-1 (Sec. 3.2 of the paper).

| Dataset | Metric | Original | Text Contam. | GT Contam. |
| :--- | :---: | :---: | :---: | :---: |
| **SST-2** | Accuracy | 48.34 ± 2.32 | **54.89 ± 0.80** | 51.02 ± 0.35 |
| **SQuAD V1** | F1 Scores | 9.07 ± 0.19 | 9.78 ± 0.12 | **11.45 ± 0.58** |
| **CNN And Daily Mail** | ROUGE-1 | 24.76 ± 1.33 | 26.84 ± 0.45 | **28.80 ± 0.08** |
| **MMLU** | Accuracy | 22.87 ± 0.09 | 23.03 ± 0.05 | **23.13 ± 0.09** |

_Table 1: Performance comparison, mean ± standard deviation over three training runs (numbers from Tables 2 and 3 of the paper). Ground-truth contamination boosts performance most clearly in generation tasks such as SQuAD and CNN/DM, whereas for the SST-2 classification task text contamination has the larger effect. The SST-2 ground-truth gain (2.7 points) is only about one baseline standard deviation, and the MMLU differences are under 0.3 points._

### 2. Dataset-Dependent Effects of Repeated Contamination
Repeated contamination is **not universally monotonic or universally inverted-U**. Under ground-truth contamination, SST-2, SQuAD, and MMLU rise and then fall back at high repetition, while CNN/DM ROUGE-1 rises at every step (24.98 to 33.88). Text contamination looks different: CNN/DM ROUGE-1 peaks at factor 1 (27.03) and is back near the baseline at 20 (25.09), SQuAD ends below its baseline (6.15 against 8.8), SST-2 stays well above it, and MMLU stays between 22.8 and 23.4. The paper calls the trend U-shaped (for these higher-is-better scores, an inverted U) and reports it for most UniEval quality scores on CNN/DM too, with fluency as the exception.

![Line charts of scores by contamination factor on SST-2, SQuAD, CNN/DM and MMLU, for ground-truth and text contamination](/assets/img/posts/paper-reviews/contamination-factor.webp)
_Figure 1: Scores against the contamination factor, the number of times the evaluation data is in the pre-training corpus. Chart drawn for this post from the numbers printed in Fig. 1 of [the paper](https://arxiv.org/abs/2401.06059); CNN/DM shows ROUGE-1 only. Each panel has its own y range, which does not start at zero. The values at factors 0 and 1 differ from the means in Table 1; the paper does not say how many runs its Fig. 1 uses._

For the tasks that decline, memorization, optimization imbalance, or distribution distortion are possible explanations, but the curve alone does not identify the mechanism. CNN/DM ROUGE under ground-truth contamination is a counterexample to a universal "too much contamination always hurts" claim. It is a limited one: on the same dataset, ROUGE under text contamination and most UniEval scores do not keep rising.

### 3. Limits of N-gram Detection
The authors also evaluate existing contamination detection methods (like n-gram overlap used in PaLM and LLaMA-2).

The most direct test is removal (Sec. 4.3, Fig. 2 of the paper). The authors drop from the pre-training corpus the documents that a direct n-gram overlap or Llama 2's definition flags, and train the model again. PaLM's definition is left out of this test because it flags very few documents. The results show no uniform pattern across removal ratios, and in some cases where more than 30% of the tokens were removed, performance stayed comparable to the original model. The paper reads this as a sign that flagged documents are not always genuinely contaminated.

The second test splits the evaluation samples by their share of contaminated tokens under Llama 2's definition, in two ways: Clean against Not Clean, and Not Dirty against Dirty. For SQuAD, "Clean" means under 70% and "Dirty" 90% or more; Llama 2 itself uses 20% and 80%. So "Clean" does not mean uncontaminated here: on average, 67% of the tokens in those samples are flagged. Here are the SQuAD F1 scores:

| Model | Clean | Not Clean | Not Dirty | Dirty |
| :--- | :---: | :---: | :---: | :---: |
| Original | 9.09 | 9.61 | 9.59 | 9.24 |
| **GT Contam.** | 9.92 | 11.39 | 11.37 | 10.21 |

_Table 2: SQuAD F1 by contamination group (numbers from the paper, Table 5)._

On SQuAD, "Dirty" samples score lower than "Not Dirty" ones, even on the model that was contaminated on purpose (10.21 against 11.37). So, as the paper puts it, comparing such groups may not be enough to conclude that a model is unaffected. False negatives, such as a paraphrase that slips past n-gram matching, are a possibility the paper names, not something these two tests measure.

---

## Conclusion & Insight
The contribution is methodological: by training GPT-2 **from scratch** with controlled contamination, the paper shows *causally* — not by post-hoc guessing — that **ground-truth contamination** inflates scores most on generation tasks. It also finds signs that the documents flagged in its removal test are not always genuinely contaminated.

### Strengths
- Controlled from-scratch training isolates the *causal* effect of contamination, which is hard to do in post-hoc studies on already-trained models.
- The Text vs. Ground-truth distinction is a useful, often-overlooked axis; the dataset-dependent repetition experiment is a concrete warning against assuming contamination has a uniform effect.

### Limitations
- Experiments stop at **GPT-2 scale**. The one larger-model test uses GPT-2-large (774M, 19.8B tokens) on CNN/DM and MMLU with a single seed. Ground-truth contamination at factor 60 (chosen to match the contamination ratio of factor 10 in the small runs) still helps against the same model trained without it: ROUGE-1 27.47 to 28.43 and MMLU accuracy 22.9 to 23.9 (Sec. 4.4, Table 4). Whether the same magnitudes hold for today's much larger LLMs is untested and may not extrapolate.
- Conclusions are tied to a specific benchmark set (SST-2/SQuAD/CNN-DM/MMLU), and several absolute scores are low. Without contamination the model is at about chance level on SST-2 (48.34%, two classes) and MMLU (22.87%, four options), so those effects are measured on a model that barely solves the task.
- It critiques existing detectors but does not deliver a robust replacement detection method.

### Open Questions / My Take
The headline lesson — leaderboard scores can be inflated by contamination, and a document flagged by n-gram overlap may not really be contaminated — is important. The open question is the **scale gap**: do these effects grow, shrink, or change shape at 100B+ parameters?
