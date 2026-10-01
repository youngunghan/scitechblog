---
title: "[Paper Review] DreamBooth: Fine Tuning Text-to-Image Diffusion Models for Subject-Driven Generation"
date: 2024-05-29 00:00:00 +0900
categories: [Paper Review, Generative AI]
tags: [Diffusion, Computer Vision, Personalization, Google Research]
description: "A deep dive into DreamBooth (CVPR 2023), a method for personalizing text-to-image diffusion models with just a few subject images."
image:
  path: assets/img/posts/paper-reviews/dreambooth-teaser.png
  alt: DreamBooth Teaser
author: seoultech
math: true
---

> **Note**: This is a review of the paper **"DreamBooth: Fine Tuning Text-to-Image Diffusion Models for Subject-Driven Generation"** (CVPR 2023, [arXiv:2208.12242](https://arxiv.org/abs/2208.12242)).
>
> **Code**: [official project page](https://dreambooth.github.io/).
>
> For a **Korean version** of this review, please visit the **[OUTTA AI Tech Blog](https://blog.outta.ai/73)**.
{: .prompt-info }

## Why I Read This Paper
With the explosive growth of Generative AI, especially text-to-image models like Stable Diffusion, the need to inject "my own data" into these models has become significant. It's not just about generating *a* dog anymore; it's about generating **"my dog, Poppi."** This is the essence of true personalization in AI.

DreamBooth is a monumental paper that solved this problem with just 3-5 images. It influenced many subsequent personalization studies, and lightweight approaches like LoRA were later combined with it. Personally, I found the idea of **"Class-specific Prior Preservation Loss"** to be incredibly elegant. The methodology of teaching the model the features of a specific instance without forgetting the general concept of the class (preventing Language Drift) was impressive, which led me to read this paper in detail.

---

## Abstract
Large text-to-image models have achieved remarkable success in synthesizing diverse images from text prompts. However, they often lack the ability to mimic the appearance of specific subjects from a given reference set and synthesize novel renditions of them in different contexts.

In this paper, the authors present a new approach for **"personalization"** of text-to-image diffusion models. Given just a few images (typically 3-5) of a subject, the method fine-tunes a pre-trained text-to-image model to bind a unique identifier with that specific subject. This allows the synthesis of photorealistic images of the subject in diverse scenes, poses, and lighting conditions.

![DreamBooth Teaser](/assets/img/posts/paper-reviews/dreambooth-teaser.png)
_Figure 1: DreamBooth can synthesize the subject (e.g., a specific dog) in various novel contexts while preserving its key identity features (from Fig. 1 of the paper)._

## Introduction
The goal of DreamBooth is to expand the language-vision dictionary of a pre-trained model such that it binds new words with specific subjects the user wants to generate. Once the new dictionary is embedded, the model can use these words to synthesize novel photorealistic images of the subject, contextualized in different scenes, while preserving their key identifying features. The effect is akin to a **"magic photo booth"**.

Large text-to-image models learn a strong semantic prior from large collections of image-caption pairs. For instance, they learn to associate the word "dog" with various instances of dogs. However, they cannot accurately reconstruct the appearance of a *specific* dog given a few reference images; they usually only create variations of the generic class.

## Context / Related Work
DreamBooth's closest predecessor is **Textual Inversion**, which personalizes by optimizing a *single new token embedding* while keeping the model frozen. DreamBooth instead **fine-tunes the whole model** with a class-specific prior-preservation loss, trading higher cost for stronger subject fidelity. It sits at the start of the subject-driven personalization line that later, lighter methods (LoRA, HyperNetworks) built on.

---

## Method
The core idea is to represent a given subject with a rare token identifier and fine-tune a pre-trained, diffusion-based text-to-image framework.

![DreamBooth Method](/assets/img/posts/paper-reviews/dreambooth-method.png)
_Figure 2: The DreamBooth fine-tuning process. The model is fine-tuned with a class-specific prior preservation loss to learn the subject instance without forgetting the general class prior (from Fig. 3 of the paper)._

### Class-specific Prior Preservation Loss
A key challenge in fine-tuning on a small set of images is **overfitting** and **language drift** (where the model forgets the general class appearance). To mitigate this, the authors propose an **autogenous class-specific prior preservation loss**.

The method involves:
1.  **Fine-tuning**: The model is fine-tuned with the input images and text prompts containing a unique identifier followed by the class name (e.g., "A [V] dog").
2.  **Prior Preservation**: To prevent the model from associating the class name (e.g., "dog") only with the specific instance, the model is supervised with its own generated samples of the general class. This ensures that the model retains its prior knowledge of the class while learning the specific subject.

**Training Details**:
-   **Iterations**: ~1000 iterations.
-   **Learning Rate**: $10^{-5}$ for Imagen, $5 \times 10^{-6}$ for Stable Diffusion.
-   **Data**: 3-5 images of the subject are sufficient.
-   **Time**: ~5 minutes on a TPUv4 or NVIDIA A100.

## Experiments
The authors created a dataset of 30 subjects (21 inanimate objects, 9 live subjects) to evaluate the method.

### Comparison with Baselines
The authors compared DreamBooth with **Textual Inversion**, another popular personalization method.

| Metric | DreamBooth (Imagen) | DreamBooth (SD) | Textual Inversion (SD) | Real Images |
| :--- | :---: | :---: | :---: | :---: |
| **DINO (Subject Fidelity)** | **0.696** | 0.668 | 0.569 | 0.774 |
| **CLIP-I (Subject Fidelity)** | **0.812** | 0.803 | 0.780 | 0.885 |
| **CLIP-T (Prompt Fidelity)** | **0.306** | 0.305 | 0.255 | N/A |

_Table 1: Quantitative comparison of subject and prompt fidelity. DreamBooth significantly outperforms Textual Inversion in preserving subject identity (DINO, CLIP-I) and prompt adherence (CLIP-T). Note that "Real Images" is not a method but a non-method upper bound; bold marks the best generative method (numbers from the paper, Table 1)._

![DreamBooth Results](/assets/img/posts/paper-reviews/dreambooth-results.png)
_Figure 3: Qualitative comparison. DreamBooth generates images that are more faithful to the subject's identity and the text prompt compared to Textual Inversion (from Fig. 4 of the paper)._

### Evaluation Metrics
1.  **CLIP-I (Subject Fidelity)**: The average pairwise cosine similarity between CLIP embeddings of generated and real images. This measures how well the subject's details are preserved.
2.  **DINO (Subject Fidelity)**: The average pairwise cosine similarity between ViT-S/16 DINO embeddings. The authors argue this is better than CLIP-I for distinguishing unique features of specific objects within the same class.
3.  **CLIP-T (Prompt Fidelity)**: The average cosine similarity between the text prompt and the image CLIP embeddings. This measures how well the generated image respects the prompt (e.g., "in the Acropolis").

---

## Conclusion & Insight
DreamBooth's contribution is a simple, elegant idea — a rare-token identifier plus a **class-specific prior-preservation loss** — that personalizes a text-to-image model from just 3–5 images without destroying its class prior.

### Strengths
- High subject fidelity from very few images (Table 1: DINO/CLIP-I well above Textual Inversion) while keeping strong prompt adherence (CLIP-T).
- Prior preservation directly targets the two failure modes of few-shot fine-tuning — overfitting and language drift — so the gains are robust rather than memorized.

### Limitations
- Fine-tuning stores a **full model copy per subject** and needs per-concept training time — heavy compared with the lightweight methods (LoRA, HyperNetworks) the field later preferred.
- Evaluation uses 30 subjects and embedding-similarity proxies (DINO/CLIP-I/CLIP-T); these do not fully capture identity leakage, editability, or multi-subject composition.
- Quality depends on the base model (Imagen vs. Stable Diffusion differ in Table 1), and a rare-token identifier can still entangle with the class.

### Open Questions / My Take
DreamBooth was a landmark that accelerated subject-driven personalization, but its weight and compute cost are exactly why adapters like LoRA took over. The open question is how far few-image personalization can go **without per-subject fine-tuning at all** (encoder-based, tuning-free methods).
