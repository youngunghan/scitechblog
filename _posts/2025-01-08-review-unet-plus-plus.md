---
title: "[Paper Review] UNet++: Redesigning Skip Connections to Exploit Multiscale Features in Image Segmentation"
date: 2025-01-08 00:00:00 +0900
categories: [Paper Review, Medical AI]
tags: [image-segmentation, u-net, deep-learning, model-architecture]
description: "A review of UNet++ (IEEE TMI 2020, online 2019), a powerful evolution of the U-Net architecture for medical image segmentation."
image:
  path: assets/img/posts/paper-reviews/unetpp-arch.webp
  alt: UNet++ node grid with down-sampling, up-sampling, dense skip connections and four deep-supervision outputs
author: seoultech
math: true
---

> **Note**: This is a review of the paper **"UNet++: Redesigning Skip Connections to Exploit Multiscale Features in Image Segmentation"** (IEEE TMI 2020 (online 2019), [arXiv:1912.05074](https://arxiv.org/abs/1912.05074)). The original nested-architecture version, **"UNet++: A Nested U-Net Architecture for Medical Image Segmentation"**, appeared at DLMIA 2018.
>
> **Code**: [official implementation](https://github.com/MrGiovanni/UNetPlusPlus). Its [license](https://github.com/MrGiovanni/UNetPlusPlus/blob/master/LICENSE) allows academic and other non-commercial research use only and states that a US patent is pending.
>
> For a **Korean version** of this review by 한영웅 and 전윤경, please visit the **[OUTTA AI Tech Blog](https://blog.outta.ai/127)**.
{: .prompt-info }

> **Update (2026-12).** The results table and the gain on liver quoted earlier (about +6) came from the DLMIA 2018 paper; both now come from the TMI paper reviewed here (+2.7). The post also said that there are loss weights to tune and no principled rule for stopping the pruning; the paper gives all losses the same weight and recommends choosing the pruning level on the validation set. The earlier version also presented the authors' aims and arguments as results, and credited deep supervision with training stability and with the gradient flow that the papers tie to dense connections.
{: .prompt-info }

## Why I Read This Paper
When studying medical image segmentation, U-Net is like a mountain you cannot avoid. But if you've ever wondered, "Why does it have to be U-Net?" or "Why do Skip Connections just simply concatenate?", UNet++ might be the answer.

This paper targets a structural limitation of U-Net, the semantic gap between encoder and decoder features, with a method called **Nested Dense Skip Connections**. I found it particularly interesting that **Deep Supervision** allows for model pruning, which is a very useful tip when model lightweighting is needed in actual clinical settings.

---

## Introduction
U-Net has been the dominant architecture for medical image segmentation. However, it has two main limitations:
1.  **Unknown Optimal Depth**: The optimal network depth varies depending on the task difficulty and data size.
2.  **Restrictive Skip Connections**: The simple skip connections in U-Net only combine features at the same resolution, which may have a "semantic gap" between the encoder and decoder.

**UNet++** addresses these issues by introducing **Nested Dense Skip Connections**. It effectively integrates U-Nets of varying depths into a single unified architecture, allowing the model to capture multiscale features more effectively.

![UNet++ node grid with down-sampling, up-sampling, dense skip connections and four deep-supervision outputs](/assets/img/posts/paper-reviews/unetpp-arch.webp)
_Figure 1: The UNet++ nodes $X^{i,j}$, where $i$ is the depth and $j$ the position along the skip pathway. A node with $j>0$ gets all earlier nodes of its row and the upsampled node from one level below. With deep supervision, $X^{0,1}$ to $X^{0,4}$ each give a segmentation output. Own drawing after the architecture described in the paper._

## Context / Related Work
UNet++ extends **U-Net** (plain same-resolution skip connections) and its wider variant **Wide U-Net** (more filters). Its nested dense pathways borrow the dense-connectivity idea from **DenseNet**, and its auxiliary losses come from **deeply-supervised networks**. The contribution is combining these to bridge the encoder–decoder semantic gap within one prunable architecture.

---

## Methods

### 1. Nested Dense Skip Connections
Unlike U-Net, which directly connects the encoder feature map to the corresponding decoder layer, UNet++ introduces intermediate convolution blocks on the skip pathways.
-   **Dense Connections**: For a node $X^{i,j}$ with $j>0$, the inputs are **all earlier nodes on the same skip pathway**, $X^{i,0},\ldots,X^{i,j-1}$, plus the upsampled output $X^{i+1,j-1}$ from the next deeper level. The concatenated tensor is then processed by the convolution block $H$. The dense connectivity is therefore inside each redesigned skip pathway, not a claim that every node in the whole network connects to every other node.
-   **Semantic Gap Reduction**: These intermediate blocks are meant to bring the low-level encoder features closer to the high-level decoder features before they are joined. The authors argue in the 2018 paper that this makes the optimization easier.

### 2. Deep Supervision
UNet++ employs **Deep Supervision**, where auxiliary loss functions are attached to the output of each decoder branch (at different depths).
-   **Training**: The outputs at $X^{0,1}$, $X^{0,2}$, $X^{0,3}$ and $X^{0,4}$ are trained at the same time. Each gets the same hybrid loss (cross-entropy plus soft Dice) with the same weight ($\eta_i = 1$).
-   **Benefits**: According to the TMI paper, the deeper and shallower sub-networks trained this way regularize each other.

### 3. Model Pruning
Thanks to deep supervision, UNet++ can be **pruned** at inference time.
-   **Fast Mode**: If a shallower sub-network yields sufficient accuracy, the deeper parts of the network can be removed during inference.
-   **Efficiency**: This allows users to trade off between performance and inference speed without retraining the model.

## Results
The expanded TMI paper evaluates six applications: five 2D tasks (EM, cell, nuclei, brain tumor, and liver) and one genuinely volumetric task. For the latter, the authors evaluate **VNet++** on LIDC-IDRI lung nodules (1,012 cases, 510 of them for training), with a $64\times64\times64$ crop around each nodule. Table IV reports IoU $71.17\pm4.53$ for V-Net and $77.05\pm2.42$ for VNet++ with deep supervision, so the redesigned connections were validated in a 3D setting as well as on 2D images.

| Method | EM | Cell | Nuclei | Brain<br>Tumor | Liver | Lung<br>Nodule<br>(3D) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **U-Net** | 88.30<br>±0.24 | 88.73<br>±1.64 | 90.57<br>±1.26 | 89.21<br>±1.55 | 79.90<br>±1.38 | 71.17<br>±4.53 |
| **Wide U-Net** | 88.37<br>±0.13 | 88.91<br>±1.43 | 90.47<br>±1.15 | 89.35<br>±1.49 | 80.25<br>±1.31 | 73.12<br>±3.99 |
| **UNet+ (w/o DS)** | 88.39<br>±0.15 | 90.71<br>±1.25 | 91.73<br>±1.09 | 90.70<br>±0.91 | 79.62<br>±1.20 | 75.93<br>±2.93 |
| **UNet+ (w/ DS)** | 88.89<br>±0.12 | 91.18<br>±1.13 | 92.04<br>±0.89 | 91.15<br>±0.65 | **82.83<br>±0.92** | 76.72<br>±2.48 |
| **UNet++ (w/o DS)** | 88.92<br>±0.14 | 91.03<br>±1.34 | **92.44<br>±1.20** | 90.86<br>±0.81 | 82.51<br>±1.29 | 76.24<br>±3.11 |
| **UNet++ (w/ DS)** | **89.33<br>±0.10** | **91.21<br>±0.98** | 92.37<br>±0.98 | **91.21<br>±0.68** | 82.60<br>±1.11 | **77.05<br>±2.42** |

_Table 1: Semantic segmentation IoU (%, mean±s.d.) from Table IV of the TMI paper; DS is deep supervision. UNet+ is the paper's intermediate model, which connects adjacent nodes with short skip connections but has no dense connections. The lung nodule column is 3D and uses the V-Net versions: V-Net, wide V-Net, VNet+ and VNet++._

UNet++, with or without deep supervision, has a higher mean IoU than U-Net in every column. It is not the best everywhere: on liver, UNet+ with deep supervision is highest (82.83), and on nuclei deep supervision does not raise the UNet++ value (92.44 without, 92.37 with).

---

## Conclusion & Insight
UNet++'s clearest contribution is redesigning the skip connections with nested dense pathways to narrow the **semantic gap**. Deep supervision makes pruning at inference possible, and the TMI paper says that the sub-networks trained together regularize each other.

### Strengths
- Nested dense skip pathways are designed to narrow the encoder–decoder semantic gap, and in Table 1 UNet++ has a higher mean IoU than U-Net and Wide U-Net in all six columns.
- Deep supervision is dual-purpose: it trains the sub-networks together, which the authors see as regularizing them, and it allows pruning at inference to trade **accuracy vs. speed** — handy for clinical deployment.

### Limitations
- More parameters than plain U-Net (9.0M against 7.8M in Table IV); the IoU gain of UNet++ with deep supervision over U-Net is +2.7 on liver, +1.8 on nuclei and +1.0 on EM (Table 1).
- The 3D evidence is limited to one lung-nodule CT task using fixed $64^3$ crops and a V-Net backbone. That supports volumetric feasibility, but not broad generalization to full-volume segmentation, other 3D organs, or other backbones.
- Pruning can cost accuracy, and the authors recommend choosing the level on a validation set. The paper reports that UNet++ $L^3$ (the network pruned at depth 3) reduces inference time by 32.2% and memory footprint by 75.6% on average while losing only 0.6 IoU points; more aggressive pruning is faster still but loses significantly more IoU.

### Open Questions / My Take
The most transferable idea is "**one architecture you can prune to the right depth**." The paper includes one 3D VNet++ experiment; the next question is whether that result holds with modern backbones and across larger, full-volume 3D datasets.
