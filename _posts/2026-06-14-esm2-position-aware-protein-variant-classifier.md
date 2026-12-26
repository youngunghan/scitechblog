---
title: "Making an ESM2 Protein Variant Classifier Practical"
description: "Position-aware ESM2 features, frozen embedding caching, and honest evaluation caveats for a supervised GOF/LOF protein variant classifier."
date: 2026-06-14 00:00:00 +0900
categories: [AI, Bioinformatics]
tags: [esm2, protein-language-model, bioinformatics, pytorch, model-evaluation]
author: seoultech
image:
  path: assets/img/posts/protein-classifier/cover_v3.webp
  alt: Protein Structure with Highlighted Mutation Analysis
math: true
mermaid: true
cite: true
---

## Introduction

The goal of this project was to build a supervised protein variant classifier for **Gain-of-Function (GOF)** and **Loss-of-Function (LOF)** labels from a wild-type sequence, a mutant sequence, and an optional mutation position. [ESM2 (Evolutionary Scale Modeling)](https://github.com/facebookresearch/esm) 650M is large enough that repeated forward passes are expensive on an 8 GB local GPU, and a single amino-acid substitution can be diluted if the model only sees a whole-sequence representation. The result is a working training pipeline, not a biological performance claim: after a fix, a cache hit no longer loads the 650M backbone, and the [maximum resident set size (RSS)](https://man7.org/linux/man-pages/man2/getrusage.2.html) falls from about 3.4 GB to about 1.2 GB.

> **Update (2026-12).** The cache table used to list elapsed times too, but its runs differed in seed, pooling and number of epochs, so those times did not show the effect of the cache fix.
{: .prompt-info }

## From the Simple Version to the Practical One

The first version of this idea was simple: run both sequences through ESM2, compare their embeddings, and train a classifier head. The practical version needed more engineering.

This post is about making that pipeline more usable and more honest:

- use mutation-position embeddings when the variant position is known,
- cache frozen ESM2 features so head training becomes cheap,
- report tiny fixture metrics as implementation checks, not biological evidence.

## Challenge 1: Choosing the Right ESM2 Framing

ESM2 can be used in several different ways. The official ESM examples include zero-shot mutation-effect scoring with masked-language-model logits. That is useful, but it is not the same task as training a supervised GOF/LOF classifier.

This project uses ESM2 as a feature extractor:

1. encode the wild-type (WT) sequence,
2. encode the mutant sequence,
3. build a variant feature from both embeddings and their difference,
4. train a small classifier head on the GOF/LOF label.

The classifier uses `0 = LOF` and `1 = GOF` throughout.

```mermaid
flowchart LR
    A["Wild-type sequence"] --> C["ESM2 encoder"]
    B["Mutant sequence"] --> D["ESM2 encoder"]
    C --> E["WT embedding"]
    D --> F["Mutant embedding"]
    E --> G["Concat WT, Mutant, Mutant - WT"]
    F --> G
    G --> H["Classifier head"]
    H --> I["LOF or GOF"]
```

This is closer to a frozen-feature linear-probe style workflow than full ESM2 fine-tuning. That trade-off is intentional: it keeps the pipeline small enough to test locally while still using ESM2's protein representation.

**Lesson:** Training a supervised GOF/LOF classifier is not the same task as zero-shot mutation-effect scoring; with ESM2 as a frozen feature extractor, the pipeline stays small enough to test locally.

## Challenge 2: Using Mutation-Position Features

The first design question was how to represent the variant. A whole-sequence [CLS (classification)](https://huggingface.co/docs/transformers/model_doc/bert) embedding is convenient, but a point mutation is local. If the CSV has a 1-based `position` column, the model can read the residue embedding at the mutated position instead of relying only on the sequence-level token.

The feature is:

$$
x = [E_{wt}(p), E_{mut}(p), E_{mut}(p) - E_{wt}(p)]
$$

Where:

- $E_{wt}(p)$ is the wild-type ESM2 embedding at residue position $p$,
- $E_{mut}(p)$ is the mutant ESM2 embedding at the same residue position,
- the difference vector gives the classifier an explicit representation of the mutation-induced shift.

The implementation keeps a safe fallback: if no `position_col` is provided, it uses the CLS embedding. When `position_col` is provided, the loader validates that the position is 1-based, within sequence bounds, and identifies a token difference after tokenization.

```python
import torch

def variant_feature(
    wt_embedding: torch.Tensor,
    mut_embedding: torch.Tensor,
) -> torch.Tensor:
    diff = mut_embedding - wt_embedding
    return torch.cat((wt_embedding, mut_embedding, diff), dim=1)
# end def
```

This feature shape is also why the classifier head receives `hidden_size * 3` inputs. With `facebook/esm2_t33_650M_UR50D`, the hidden size is `1280`, so the cached feature dimension is `3840`.

**Lesson:** A point mutation is local, so a known position lets the model read the residue embedding there instead of relying only on the sequence-level token.

## Challenge 3: Making ESM2 650M Usable with Cached Features

Running ESM2 forward passes every epoch is wasteful when the backbone is frozen. The practical fix is to precompute features once, store them with metadata, and train only the classifier head afterward.

The normal training command for [`code/train_esm_classifier.py`](https://github.com/youngunghan/protein-variant-classifier/blob/6b8bcd57a4964f1f788f96fb934ae485986c5f25/code/train_esm_classifier.py) looks like this:

```bash
python code/train_esm_classifier.py \
  --train_csv data/train.csv \
  --val_csv data/val.csv \
  --position_col position \
  --output_dir runs/esm2_variant_real_position_head \
  --batch_size 1 \
  --max_len 512 \
  --epochs 30 \
  --embedding_cache on
```

The cache stores both the feature tensor and enough metadata to reject stale cache files:

- model and tokenizer name,
- requested model revision,
- resolved model commit hash when available,
- `max_len` and truncation policy,
- pooling policy,
- record hash,
- feature dimension.

One useful bug surfaced during cache-reuse testing: the script was still loading the 650M ESM2 model before checking whether valid cached features already existed. After moving the cache check earlier and using lightweight model config metadata first, valid cache hits can train the head without instantiating the ESM2 backbone.

| Run | Cache behavior | Max RSS |
|---|---|---:|
| Position seed 13 | Build cache | 3,381,948 KB |
| Position seed 17 before fix | Reuse cache but still load ESM2 | 3,381,868 KB |
| Position seed 19 after fix | Reuse cache and skip ESM2 load | 1,189,564 KB |
| CLS seed 13, 100 epochs after fix | Reuse cache and skip ESM2 load | 1,189,584 KB |

The memory footprint drops from about 3.4 GB RSS to about 1.2 GB RSS on a cache hit, because the 650M backbone is not loaded.

The table comes from the repository's [ESM2 position ablation report](https://github.com/youngunghan/protein-variant-classifier/blob/6b8bcd57a4964f1f788f96fb934ae485986c5f25/docs/reports/esm2-position-ablation-2026-06-14.md) at commit `6b8bcd5`, which does not say how Max RSS was measured. The CLS run in the last row used a learning rate of `1e-3`. The report gives a command for every row except "Position seed 17 before fix". For that row, the public script shows the two load orders: at commit [`c70648f`](https://github.com/youngunghan/protein-variant-classifier/blob/c70648f530a8e71b430e7ab4d0a188138958f72e/code/train_esm_classifier.py) it creates the ESM2 model first and looks for the cache afterwards, while at [`6b8bcd5`](https://github.com/youngunghan/protein-variant-classifier/blob/6b8bcd57a4964f1f788f96fb934ae485986c5f25/code/train_esm_classifier.py) it looks for the cache first and creates the model only when a cache it needs is missing or not valid.

**Lesson:** Precompute the features of a frozen backbone once, and check the cache before loading the model; in the run before the fix, a cache hit left Max RSS at about 3.4 GB.

## Challenge 4: Reporting Tiny-Fixture Results Honestly

The project includes a tiny assignment fixture that is useful for testing the implementation path:

| Variant | Label | Position | Count in train | Count in validation |
|---|---:|---:|---:|---:|
| `D26G` | 0 | 26 | 8 | 1 |
| `L25K` | 1 | 25 | 4 | 1 |

This fixture is intentionally small. The validation rows duplicate mutation patterns from training, so the results below should be read as an **in-sample smoke check**, not as a real validation result.

In the definitions below, TP and TN are the numbers of true positives and true negatives, AUROC is the area under the receiver operating characteristic curve, and AUPRC is the area under the precision-recall curve.

| Metric | Definition |
|---|---|
| Accuracy | $\frac{TP + TN}{\text{all examples}}$; the predicted class is the index returned by `torch.argmax(outputs, dim=1)` |
| AUROC | area under the curve of true-positive rate against false-positive rate, over all score thresholds |
| AUPRC | average precision, $\sum_n (R_n - R_{n-1}) P_n$, with recall $R_n$ and precision $P_n$ at the $n$-th threshold |

Average precision is not the area that the trapezoidal rule gives under the precision-recall curve. For the two ranking metrics, see scikit-learn's pages on [the ROC curve](https://scikit-learn.org/stable/modules/model_evaluation.html#receiver-operating-characteristic-roc), [`roc_auc_score`](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.roc_auc_score.html) and [`average_precision_score`](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html); the public script computes both with the functions in [`code/metrics.py`](https://github.com/youngunghan/protein-variant-classifier/blob/6b8bcd57a4964f1f788f96fb934ae485986c5f25/code/metrics.py).

The rows below also come from the [ablation report](https://github.com/youngunghan/protein-variant-classifier/blob/6b8bcd57a4964f1f788f96fb934ae485986c5f25/docs/reports/esm2-position-ablation-2026-06-14.md), which has a command for each of these three runs. In the run names, `lr` is the learning rate. The two fixture files, `tests/fixtures/esm2_position_ablation_train.csv` and `tests/fixtures/esm2_position_ablation_val.csv`, are committed in the same tree.

| Run | Epoch | Train loss | Validation loss | Validation accuracy | AUROC | AUPRC |
|---|---:|---:|---:|---:|---:|---:|
| Position seed 13 | 1 | 0.5533 | 0.4009 | 1.0000 | 1.0000 | 1.0000 |
| Position seed 13 | 5 | 0.0628 | 0.0537 | 1.0000 | 1.0000 | 1.0000 |
| Position seed 13 | 20 | 0.0045 | 0.0045 | 1.0000 | 1.0000 | 1.0000 |
| CLS seed 13 | 1 | 0.6966 | 0.7098 | 0.5000 | 1.0000 | 1.0000 |
| CLS seed 13 | 20 | 0.6088 | 0.7036 | 0.5000 | 1.0000 | 1.0000 |
| CLS seed 13, lr 1e-3 | 100 | 0.0308 | 0.0224 | 1.0000 | 1.0000 | 1.0000 |

These numbers are easy to misread. AUROC and AUPRC are `1.0` because the two validation examples are correctly ordered, but the two examples are not independent evidence. The CLS run also shows why ranking metrics and threshold metrics can diverge: it orders the examples correctly, while the default threshold stays at 50% accuracy through 20 epochs.

The right conclusion is modest:

- position-aware features cross the default threshold quickly on this tiny fixture,
- CLS features can eventually fit the same fixture with a changed learning rate and more epochs,
- this is not a controlled ablation and does not prove position pooling generalizes better on real GOF/LOF data.

For real data, I would report AUROC and AUPRC only with the split definition attached, such as "protein-disjoint validation" or "random-row validation." Without that split context, the metric is easy to overstate.

**Lesson:** Read metrics on two duplicated validation examples as an in-sample smoke check, not as a real validation result.

## Results

The useful result of this project is a working training pipeline, not a biological performance claim.

On a cache hit after the fix, maximum RSS dropped from about 3.4 GB to about 1.2 GB (Challenge 3). On the tiny fixture, AUROC and AUPRC were 1.0 in every row of the Challenge 4 run table, an in-sample smoke check and not a measure of model quality (Challenge 4).

What the current implementation has exercised:

- real `facebook/esm2_t33_650M_UR50D` loading through Hugging Face Transformers,
- CUDA forward passes for wild-type and mutant sequences,
- optional mutation-position pooling,
- frozen feature cache generation and reuse,
- head-only classifier training from cached features,
- automatic class weights from the training label distribution,
- validation loss, accuracy, AUROC, and AUPRC reporting,
- checkpoint and metrics output.

This post does not list the environment of the runs behind the tables in Challenge 3 and Challenge 4. The local 650M smoke run used this environment:

| Item | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 2080 |
| GPU memory | 8192 MiB |
| PyTorch | 2.9.1+cu128 |
| Transformers | 4.57.3 |
| Model | `facebook/esm2_t33_650M_UR50D` |
| Fresh Hugging Face cache size | 2.5 GB |

That smoke run completed the download/cache path, ESM2 CUDA load, wt/mut forward passes, frozen feature cache writing, one epoch of head training, and checkpoint writing. Its validation set had only two assignment-provided examples, both duplicating mutation patterns in training, so its AUROC/AUPRC should not be interpreted as model quality.

## What Didn't Work / Limitations

- The current fixture does not prove biological generalization. It repeats two mutation patterns and has duplicated train/validation patterns.
- A random row split can leak protein, gene, family, patient, or source-dataset information. Real evaluation should use a group-aware split when possible.
- The position-aware path currently targets single substitutions. Insertions, deletions, and complex variants need a different representation policy.
- Long proteins can be truncated by `max_len`. When using `position_col`, the script fails explicitly if the variant residue is truncated, but a production pipeline should inspect truncation rates.
- The CLS-vs-position result is not a clean ablation because learning rate, conditioning, seed, and the tiny fixture design are all confounders.
- The backbone is frozen. [LoRA (Low-Rank Adaptation)](https://arxiv.org/abs/2106.09685), adapters, or partial unfreezing were not compared.

The next meaningful experiment is not another tiny fixture run. It is a real GOF/LOF dataset with a protein-, gene-, family-, or patient-disjoint validation split and baselines that include both simple substitution features and ESM-style zero-shot scores.

## Conclusion

This project changed how I would write about protein-language-model experiments.

1. For point mutations, mutation-position embeddings are a mutation-local candidate worth testing against a whole-sequence CLS baseline; this fixture does not establish which is the stronger default.
2. Frozen embedding caches make ESM2 650M practical for repeated classifier-head experiments on limited hardware.
3. Tiny smoke-test metrics should be labeled as pipeline validation, not as biological or clinical validation.

The code path matters, but so does the evidence level behind each claim.

## Resources

- Code: [`protein-variant-classifier` at commit `6b8bcd5`](https://github.com/youngunghan/protein-variant-classifier/tree/6b8bcd57a4964f1f788f96fb934ae485986c5f25)
- Model: [`facebook/esm2_t33_650M_UR50D` model card](https://huggingface.co/facebook/esm2_t33_650M_UR50D) on Hugging Face
- Zero-shot scoring: the [variant-prediction example](https://github.com/facebookresearch/esm/tree/main/examples/variant-prediction) in the ESM repository, which uses ESM-1v and the MSA (multiple sequence alignment) Transformer, not ESM-2
- Earlier post: [Building a Protein Variant Classifier with ESM2 and Multi-GPU Training]({% post_url 2025-11-30-protein-variant-classification-esm2 %})
