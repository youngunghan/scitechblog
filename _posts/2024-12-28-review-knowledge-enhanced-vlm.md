---
title: "[Paper Review] Knowledge-enhanced Visual-Language Pre-training on Chest Radiology Images"
date: 2024-12-28 00:00:00 +0900
categories: [Paper Review, Medical AI]
tags: [vlm, medical-imaging, pre-training, knowledge-graph]
description: "Review of Knowledge-enhanced Auto Diagnosis (KAD), a model that integrates medical domain knowledge into vision-language pre-training."
image:
  path: assets/img/posts/paper-reviews/kad-overview.webp
  alt: KAD Overview
author: seoultech
---

> **Note**: This is a review of the paper **"Knowledge-enhanced Visual-Language Pre-training on Chest Radiology Images"** ([Nature Communications 2023](https://doi.org/10.1038/s41467-023-40260-7), [arXiv:2302.14042](https://arxiv.org/abs/2302.14042)).
>
> **Code**: [official implementation](https://github.com/xiaoman-zhang/KAD).
>
> For a **Korean version** of this review, please visit the **[OUTTA AI Tech Blog](https://blog.outta.ai/103)**.
{: .prompt-info }

> **Update (2026-12).** The second figure showed label efficiency, not attention maps; both figures are now here. The edge over the average of three radiologists holds for MCC, not for mean F1, and the unseen-class results come from PadChest, not CheXpert. The paper and the official README also name different starting checkpoints for the knowledge encoder. The paper's ablation finds the Disease Query Network critical and the choice of entity extractor minor.
{: .prompt-info }

## Why I Read This Paper
There have been many attempts to apply Vision-Language Models (VLMs) to the medical AI field, but simply aligning images with text, like CLIP, has clear limitations. In medical data, the relationships between specialized terms (e.g., "Pneumonia", "Pneumothorax")—the Knowledge Graph—are crucial.

This paper (KAD) tackles the question, **"How can we inject the domain knowledge possessed by doctors into the model?"** by taking a direct approach using the UMLS, a massive medical knowledge graph. The result that its **zero-shot predictions scored a higher MCC than the average of three radiologists on three of the five CheXpert competition pathologies, with statistical significance** was particularly impressive, making it a must-read for any medical AI researcher.

---

## Introduction
Recent vision-language models (e.g., CLIP) have shown great success in general domains. However, in the medical domain, simply aligning images with raw textual reports is insufficient due to the fine-grained nature of medical tasks and the need for specialized domain knowledge.

This paper introduces **Knowledge-enhanced Auto Diagnosis (KAD)**, a novel framework that integrates structured medical knowledge into vision-language pre-training. KAD leverages the **Unified Medical Language System (UMLS)** to guide the learning of visual representations, enabling the model to better understand complex medical concepts and relationships.

![KAD Overview](/assets/img/posts/paper-reviews/kad-overview.webp)
_Figure 1: Overview of the KAD framework: (a) the medical knowledge base, (b) the knowledge encoder trained on it, (c) the pre-training stage that aligns chest X-rays with extracted clinical entities and trains the Disease Query Network, and (d) zero-shot inference with a disease name as the query. Fig. 1 of [Zhang et al. (2023)](https://doi.org/10.1038/s41467-023-40260-7), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); resized._

## Context / Related Work
Medical VLMs such as **ConVIRT** and **CheXzero** (CLIP fine-tuned on chest X-rays and their reports) align images with raw reports but ignore structured medical knowledge, while supervised baselines like **CheXNet** need per-pathology labels. KAD's contribution is injecting a **UMLS knowledge graph** (with RadGraph entity extraction) into pre-training, enabling knowledge-aware zero-shot diagnosis that neither line offers. It is not the first step in that direction: [MedKLIP](https://arxiv.org/abs/2301.02228), an earlier model by the same authors and one of the paper's baselines, already used entity descriptions from a knowledge base.

---

## Methods

### a. Knowledge Base & Encoder
The authors construct a knowledge base using UMLS, which contains medical concepts (entities) and their relationships (triplets).
-   **Knowledge Graph**: Represents concepts and their relations as triplets (the paper's example: _adenoviral pneumonia_, _has finding site_, _lungs pair_).
-   **Knowledge Encoder**: A text encoder (initialized from PubMedBERT according to the paper; the [official README](https://github.com/xiaoman-zhang/KAD)'s pre-training command starts from `GanjinZero/UMLSBert_ENG` instead) is pre-trained on this knowledge graph using contrastive learning. This is meant to make the text embeddings capture the semantic relationships defined in the medical ontology.

### b. Image-Text Contrastive Learning
This stage aligns chest X-ray images with the clinical entities extracted from their reports, and it trains the Disease Query Network, which the paper's ablation finds to be the critical component.
-   **Image Encoder**: Uses ResNet-50 or ViT to extract visual features.
-   **Entity Extraction**: Instead of using raw reports, the authors extract clinical entities and presence information for observations such as _effusion_, with RadGraph (the default), ChatGPT or heuristic rules. This filters out noise and focuses on medically relevant information.
-   **Disease Query Network (DQN)**: A Transformer-based module that takes a disease name as a query and interacts with the image features to predict the presence of the pathology.

### c. Training Objectives
The model is trained with two main losses:
1.  **Contrastive Loss**: Aligns the image embeddings with the text embeddings of the extracted entities.
2.  **DQN Loss**: A binary cross-entropy loss that optimizes the Disease Query Network for pathology classification.

## Results

### Performance on Seen Classes
On the **PadChest** dataset, KAD's zero-shot diagnosis significantly outperforms the fully supervised CheXNet on five of the seven classes that have a CheXNet score. The main text gives CheXNet's per-pathology AUCs only graphically (Fig. 2a), so the table below lists KAD's exact AUCs (with 95% confidence intervals) and notes the qualitative comparison against CheXNet.

| Pathology | KAD AUC (95% CI) | vs. CheXNet |
| :--- | :---: | :---: |
| **Atelectasis** | 0.809 (0.796–0.822) | KAD higher |
| **Cardiomegaly** | 0.916 (0.913–0.919) | KAD higher |
| **Consolidation** | 0.910 (0.896–0.924) | KAD higher |
| **Edema** | 0.966 (0.958–0.974) | KAD higher |
| **Pneumonia** | 0.835 (0.829–0.842) | KAD higher |

_Table 1: KAD zero-shot AUC scores on the PadChest dataset. On these five of the seven classes that have a CheXNet score, KAD significantly outperforms the fully supervised CheXNet (Fig. 2a of the paper)._

### Generalization to Unseen Classes
A key strength of KAD is its zero-shot and few-shot capabilities.
-   **Zero-shot**: On PadChest, KAD reaches an AUC of at least 0.900 on 31, and at least 0.700 on 111, of the 177 unseen classes, the ones that the Disease Query Network did not see in training.
-   **Against radiologists**: Separately, on the five CheXpert competition pathologies, KAD's zero-shot MCC is significantly higher than the average of three radiologists on atelectasis, edema and pleural effusion. On F1 the average difference is not significant; only edema is significantly better. Both scores need decision thresholds, which the authors tune on a validation set. This is a result on that benchmark, not a claim about all settings.
-   **Data Efficiency**: In fine-tuning settings with only 1% of labeled data, KAD outperforms the compared methods by a large margin on ChestXray14 (Figure 2).

![KAD Data Efficiency](/assets/img/posts/paper-reviews/kad-data-efficiency.webp)
_Figure 2: AUC and F1 on ChestXray14 (macro average over the diseases) when 0%, 1%, 10% and 100% of the labeled data is used for fine-tuning. KAD (red) is highest at every ratio; at 0% (zero-shot) only the image-text models have bars. Fig. 3 of [Zhang et al. (2023)](https://doi.org/10.1038/s41467-023-40260-7), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); unchanged._

![KAD Qualitative Results](/assets/img/posts/paper-reviews/kad-results-qualitative.webp)
_Figure 3: Zero-shot attention maps on randomly chosen ChestX-Det10 samples. In each half, the first column is the input X-ray with the radiologists' boxes in red; the other three are attention maps from KAD, KAD-512 and KAD-1024 (higher input resolutions), with red for high and blue for low attention. The authors report that the attended regions match the radiologists' diagnoses well; in these samples, some hot spots also fall outside the boxes. Fig. 6 of [Zhang et al. (2023)](https://doi.org/10.1038/s41467-023-40260-7), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); resized._

---

## Conclusion & Insight
KAD's contribution is injecting a structured medical **knowledge graph (UMLS)** into vision-language pre-training, yielding strong zero-shot diagnosis, also for many diseases that the Disease Query Network did not see in training. Localization is weaker: on ChestX-Det10 the peak of the attention map hits the region that radiologists marked in 39.1% (KAD) to 48.5% (KAD-1024) of the cases, averaged over ten classes (Supplementary Table 4 of the paper).

### Strengths
- Knowledge-guided pre-training gives competitive zero-shot AUCs and high data efficiency (strong with only 1% labels), valuable where labeled medical data is scarce.
- The Disease Query Network's attention maps show where the model looks for each queried disease, which adds a degree of explainability.

### Limitations
- Scope is **chest X-rays** only; transfer to other modalities/organs is untested here. The authors also expect low accuracy for a pathology that has no relation to other diseases in the knowledge base and is never mentioned in the reports. The choice of entity extractor made little difference: with RadGraph, ChatGPT or heuristic rules, the zero-shot AUCs stay within 0.02 of each other (Table 1 of the paper).
- The advantage over the average of three radiologists is an MCC result on three of the five CheXpert competition pathologies (on F1, only edema is significantly better) — not a general clinical claim.
- AUC and attention-overlap are not clinical evidence: real trust needs prospective validation, calibration, and workflow study.

### Open Questions / My Take
The transferable idea is that **high-quality domain knowledge can substitute for data volume**. Open questions: how much do results hinge on the specific ontology, and does attention-based explainability actually change clinician decisions? Future medical VLM work will likely focus on integrating high-quality domain knowledge, not just scaling data.
