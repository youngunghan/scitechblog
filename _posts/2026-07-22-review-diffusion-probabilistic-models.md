---
title: "[Paper Review] Deep Unsupervised Learning using Nonequilibrium Thermodynamics"
date: 2026-07-22 10:30:00 +0900
categories: [Paper Review, Generative AI]
tags: [diffusion-models, generative-ai, variational-bound, nonequilibrium-thermodynamics, classifier-guidance, icml]
description: "A review of Sohl-Dickstein et al.'s Deep Unsupervised Learning using Nonequilibrium Thermodynamics (ICML 2015, arXiv:1503.03585), read from an implementer's seat after auditing a broken reimplementation of it."
author: seoultech
image:
  path: assets/img/posts/paper-reviews/dpm-beta-schedule.png
  alt: Two line charts side by side, showing the noise schedule beta_t of the 2015 paper's stated formula, of its released code's baseline and of DDPM's linear schedule, and the signal retained, sqrt(alpha_bar_t), on a log scale, with the stated formula's final zero shown as a cross at the bottom edge
math: true
mermaid: true
pin: true
cite: true
---

> **Note**: This is a review of **"Deep Unsupervised Learning using Nonequilibrium Thermodynamics"** (Sohl-Dickstein, Weiss, Maheswaranathan & Ganguli; ICML 2015, PMLR v37 pp. 2256-2265; [arXiv:1503.03585](https://arxiv.org/abs/1503.03585), [doi:10.48550/arXiv.1503.03585](https://doi.org/10.48550/arXiv.1503.03585)).
>
> **Code**: [Sohl-Dickstein/Diffusion-Probabilistic-Models](https://github.com/Sohl-Dickstein/Diffusion-Probabilistic-Models) (the authors' Theano/Blocks reference implementation).
>
> For a thorough Korean walkthrough, see 최민서 (Choi Min-seo)'s **["Deep Unsupervised Learning using Nonequilibrium Thermodynamics" 논문 리뷰](https://outta.tistory.com/109)** (OUTTA AI Tech Blog, 2025-01-03). This post doesn't retread that ground -- see below.
>
> All figures here are original -- the paper's arXiv license (`nonexclusive-distrib/1.0`) is not Creative Commons, and one panel (Fig. 4b) is itself reproduced there with permission from another paper, so nothing is reproduced from the PDF. Tables and equations are retyped from the source (facts/equations aren't copyrightable expression).
>
> Equation numbers in this review follow the [arXiv HTML rendering of v8](https://arxiv.org/html/1503.03585v8). The v8 PDF numbers Eqs. 1-10 the same way; the later equations cited here are one lower there (Eq. 25 here is Eq. 24 in the PDF).
{: .prompt-info }

> **Update (2026-12).** Corrected since the first version:
>
> - The higher CIFAR-10 bounds were not withdrawn before publication: the ICML proceedings print them, and arXiv v8 corrected them. Equation numbers follow the v8 HTML, not v3.
> - DDPM does cite this paper for the entropy bounds, and Dhariwal & Nichol do for the guidance step. That step is an approximation for smooth functions.
> - The closed form of the forward posterior is not a DDPM addition. The code released with this paper already computes it.
> - The released code's schedule differs from the text on purpose. It is close to $(T-t+2)^{-1}$, not equal to it.
> - A zero-output Eq. 66 does not recover the forward mean, and the "Perfect model" row is a reference point, not a ceiling.
{: .prompt-info }

## Why I Read This Paper

I came to this paper backwards, via [an audit of a broken PyTorch reimplementation of it]({% post_url 2026-07-22-dpm-mnist-audit %}) whose MNIST path had quietly dropped the forward posterior at the heart of the paper's training objective. Fixing that meant reading the 2015 paper closely enough to know exactly which quantity was missing, and why the training sum starts at $t=2$, not $t=1$ -- a different kind of reading than a first-pass summary turns up.

최민서's OUTTA review linked above already walks through the abstract, the introduction and the algorithm (Section 2), so this is not another walkthrough. It is written from an implementer's seat instead: an architectural detail that's a common source of bugs, a footnote that already suggests a fixed noise schedule, as DDPM later used, a table cell that disagrees with the text next to it, and a derivation in Appendix C that Dhariwal & Nichol (2021) later credit in their section on classifier guidance.

---

## Introduction

The paper opens from an old tension in generative modeling: **tractability versus flexibility**. A model flexible enough to fit any data distribution usually has an intractable normalizing constant $Z$, so $p(x) = \phi(x)/Z$ can't be evaluated, sampled cheaply, or fit by maximum likelihood without an approximation. The introduction surveys the existing menu -- mean field, variational Bayes, contrastive divergence, minimum probability flow, score matching, pseudolikelihood, loopy belief propagation, non-parametric methods -- then proposes a different escape hatch.

The idea in one sentence: build a Markov chain that slowly destroys structure in the data with a simple diffusion kernel until the data distribution has become a known one (isotropic Gaussian, or independent Bernoulli), then **learn to run that chain backwards**. Because the forward chain takes small steps of a simple, tractable functional form, the reverse chain can share that same form -- so the generative model becomes, layer by layer, a sequence of regressions.

The paper's stated payoff (§1.1): extreme flexibility, **exact sampling** (no MCMC, no rejection), easy multiplication with other distributions (posteriors like inpainting fall out almost free), and cheap log-likelihood evaluation. Against the contemporaneous VAE line (§1.2) it claims five distinguishing features: that same multiplication property; ideas from physics, quasi-static processes and annealed importance sampling (AIS) rather than from variational Bayes; no separate inference network to train, since the forward process *is* the inference process; **thousands of layers** instead of a handful; and analytic entropy-production bounds per step.

There is no boxed Algorithm 1 anywhere -- training and sampling are described entirely in prose, unlike DDPM's Algorithms 1 and 2.

## Context / Related Work

The paper positions itself mainly against three neighborhoods: the **classical intractability toolbox** above (approximations that, in the paper's words, "ameliorate, but do not remove, this tradeoff"); **wake-sleep and the VAE family** (Kingma & Welling; Gregor, Danihelka, Mnih, Blundell & Wierstra; Rezende, Mohamed & Wierstra) -- the family the Introduction's "no inference network" and physics-framing claims (quasi-static processes, Jarzynski's equality, AIS) are directed against; and a **physics lineage** (Burda et al.'s reverse-AIS estimator, Langevin dynamics, the Fokker-Planck equation, and the Kolmogorov forward/backward equations, Feller 1949, that justify why a reverse chain can share the forward chain's form in the small-step limit).

This is not a review of DDPM, which postdates this paper by five years and is never mentioned in it -- but because much of what follows will sound familiar to DDPM readers, I flag the connection at each relevant point.

---

## Method

### 1. Forward and reverse trajectories, in two flavors

Superscripts index diffusion timesteps: $x^{(0)}$ is a data point, $x^{(T)}$ is pure noise, and $q$/$p$ denote the forward and reverse processes. The forward step (Eq. 2) applies a fixed kernel $T_\pi(x^{(t)} \mid x^{(t-1)}; \beta_t)$ at rate $\beta_t$, chosen so the kernel's own invariant distribution $\pi$ (Eq. 1) is the chain's endpoint. The paper works out two instantiations, side by side in Table App.1:

| | Gaussian | Binomial |
|---|---|---|
| Base distribution $\pi(x^{(T)})$ | $\mathcal{N}(x^{(T)}; 0, I)$ | $B(x^{(T)}; 0.5)$ |
| Forward kernel $q(x^{(t)}\mid x^{(t-1)})$ | $\mathcal{N}\left(x^{(t)}; x^{(t-1)}\sqrt{1-\beta_t},\, I\beta_t\right)$ | $B\left(x^{(t)}; x^{(t-1)}(1-\beta_t) + 0.5\beta_t\right)$ |
| Reverse kernel $p(x^{(t-1)}\mid x^{(t)})$ | $\mathcal{N}\left(x^{(t-1)}; f_\mu(x^{(t)}, t),\, f_\Sigma(x^{(t)}, t)\right)$ | $B\left(x^{(t-1)}; f_b(x^{(t)}, t)\right)$ |
| Training targets | $f_\mu,\, f_\Sigma,\,$ and $\beta_{1\ldots T}$ | $f_b$ only |

_Table App.1 (partial, retyped): the paper's own cheat-sheet, between Appendices B and C. I kept only the rows relevant here, in the paper's order, and shortened the labels and the training targets._

The Gaussian forward kernel here is byte-for-byte what DDPM later calls its forward process. What is *not* in this paper is the closed-form marginal $q(x^{(t)}\mid x^{(0)})$ DDPM writes explicitly in terms of $\bar\alpha_t = \prod_{s\le t}(1-\beta_s)$ -- there is no $\bar\alpha$ notation anywhere here. The paper only asserts that the relevant entropies and KLs "can be analytically computed given $x^{(0)}$ and $x^{(t)}$" (end of Appendix B.4); DDPM writes that closed form out (the code released with the 2015 paper already computes it) and reparameterizes on top of it.

Look at the **Training targets** row: for the Gaussian case, the schedule $\beta_{1\ldots T}$ is itself a training target -- learned, not fixed (Section 3 below, the row this paper most directly disagrees with itself over).

For the binomial case $\beta$ cannot be learned this way at all: "the discrete state space makes gradient ascent with frozen noise impossible" (§2.4.1), so it is set analytically to erase a constant fraction $1/T$ of signal per step, $\beta_t = (T-t+1)^{-1}$.

Sampling (§2.2, Eq. 5) draws $x^{(T)} \sim \pi$ and runs the learned reverse kernel down to $x^{(0)}$ -- $T-1$ sequential network evaluations plus the fixed final step (Eq. 45, Section 2 below), no shortcuts. The paper is explicit these are **true samples**, not the mean of the final Gaussian -- a distinction its Figure App.1 caption calls out for MNIST.

### 2. From an intractable integral to a trainable bound

The model likelihood (Eq. 6) is $p(x^{(0)}) = \int dx^{(1\ldots T)}\, p(x^{(0\ldots T)})$, an integral the paper calls naively intractable. The move (Eqs. 7-9) is importance sampling, "taking a cue from annealed importance sampling" and the Jarzynski equality: multiply and divide by the forward conditional $q(x^{(1\ldots T)}\mid x^{(0)})$, turning the integral into an importance-weighted expectation over forward-process samples,

$$
p(x^{(0)}) = \int dx^{(1\ldots T)}\; q(x^{(1\ldots T)}\mid x^{(0)}) \cdot p(x^{(T)}) \prod_{t=1}^{T} \frac{p(x^{(t-1)}\mid x^{(t)})}{q(x^{(t)}\mid x^{(t-1)})}. \tag{9}
$$

The training objective is the expected log-likelihood over the data distribution,

$$
L = \int dx^{(0)}\, q(x^{(0)}) \log p(x^{(0)}), \tag{10}
$$

with Eq. 9 substituted inside the log (Eq. 11 in the PDF, not reproduced here). Jensen's inequality then moves the log inside the expectation over the *whole trajectory* rather than just $x^{(0)}$, which can only lower the value:

$$
\begin{aligned}
L \;&\ge\; \int dx^{(0\ldots T)}\, q(x^{(0\ldots T)}) \\
&\qquad \times \log\!\left[\, p(x^{(T)}) \prod_{t=1}^{T} \frac{p(x^{(t-1)}\mid x^{(t)})}{q(x^{(t)}\mid x^{(t-1)})} \,\right] \;=:\; K,
\end{aligned} \tag{13,14}
$$

so $L \ge K$, and Appendix B reduces $K$ (via the entropy identities in B.1, the edge-effect trick in B.2 below, and the Bayes-rule swap in B.3-B.4) to the form the paper actually trains against:

$$
K = -\sum_{t=2}^{T} \int dx^{(0)}\,dx^{(t)}\; q\!\left(x^{(0)}, x^{(t)}\right) \, D_{\mathrm{KL}}\!\Big(\, q(x^{(t-1)}\mid x^{(t)}, x^{(0)}) \;\Big\|\; p(x^{(t-1)}\mid x^{(t)}) \,\Big) \; + \; H_q\!\left(X^{(T)} \mid X^{(0)}\right) - H_q\!\left(X^{(1)} \mid X^{(0)}\right) - H_p\!\left(X^{(T)}\right). \tag{15}
$$

That KL term is the heart of the paper: it matches the learned reverse kernel $p(x^{(t-1)}\mid x^{(t)})$ to the **forward posterior conditioned on the clean data**, $q(x^{(t-1)}\mid x^{(t)}, x^{(0)})$. Five years later, DDPM calls this KL term $L_{t-1}$. It writes out the closed form of that posterior (via $\bar\alpha_t$; the code released with the 2015 paper already computes it), predicts the noise $\epsilon$ instead of the mean, and gets its best sample quality from a reweighted version of this objective, $L_{\mathrm{simple}}$.

First, **why the sum starts at $t=2$, not $t=1$**: Appendix B.2 handles the $t=0$ edge case by *defining* the final reverse step to equal the forward step run backwards,

$$
p(x^{(0)} \mid x^{(1)}) \;=\; q(x^{(1)} \mid x^{(0)}) \, \frac{\pi(x^{(0)})}{\pi(x^{(1)})} \;=\; T_\pi\!\left(x^{(0)} \mid x^{(1)}; \beta_1\right), \tag{45}
$$

removing that step from the sum entirely -- it's a fixed identity, not learned -- which is why Eq. 15's KL sum runs $t = 2 \ldots T$. Second, the bound becomes an equality ($L = K$ in Eq. 14) when the forward and reverse trajectories are identical, which the paper calls a **quasi-static process**. The closer the two are, the tighter the bound, and a longer trajectory allows a smaller $\beta$ per step (§2.2). The $K$ values in Table 1 are *lower bounds* in this sense. The MNIST numbers in Table 2 are not; they are Parzen-window estimates.

### 3. Setting the diffusion rate $\beta_t$ -- the footnote on fixed schedules

Table App.1's "Training targets" row says the Gaussian case learns $\beta_{1\ldots T}$. Section 2.4.1's text is more careful: "we **learn** the forward diffusion schedule $\beta_{2\ldots T}$ by gradient ascent on $K$. The variance $\beta_1$ of the first step is fixed to a small constant to prevent overfitting." That's already a small inconsistency -- the table's blanket $\beta_{1\ldots T}$ vs. the text's $\beta_{2\ldots T}$ with $\beta_1$ held out (the first of three, cataloged below).

The sentence that matters most is a footnote on the word "learn," easy to skip past:

> "Recent experiments suggest that it is just as effective to instead use the same fixed $\beta_t$ schedule as for binomial diffusion."

The paper describes gradient ascent on $\beta$ with "frozen noise" (the reparameterization trick), then, in a footnote, suggests that a fixed schedule works just as well. That anticipates DDPM's decision, five years later, to fix $\beta_t$ to a hand-set schedule and drop it from the learned parameters entirely -- DDPM states that design choice without citing this footnote.

The Gaussian case has no closed-form schedule of its own anywhere in this paper -- Table App.1's "Training targets" row ($\beta_{1\ldots T}$) and the text quoted above ($\beta_{2\ldots T}$) both say that the schedule is *learned* for Gaussian diffusion, not given analytically. What footnote 2 licenses is reusing the schedule the paper derives for the *other* branch: the binomial case's closed form from Section 1 above, $\beta_t = (T-t+1)^{-1}$ (§2.4.1, forced there by the discrete-state-space constraint already quoted). That formula is never derived for Gaussian diffusion in this paper; footnote 2 is the entire justification for carrying it over. DDPM's schedule is linear from $10^{-4}$ to $0.02$. Both are fixed in advance rather than learned, but they look nothing alike -- and, as the paragraphs after the code show, the paper's released code does not use exactly that formula:

```python
import numpy as np


def sohl_dickstein_2015_paper_schedule(T: int) -> np.ndarray:
    # beta_t = (T-t+1)^-1 -- binomial formula (Sec. 2.4.1), via footnote 2
    t = np.arange(1, T + 1)
    return 1.0 / (T - t + 1)
# end def


def sohl_dickstein_2015_code_baseline_schedule(T: int) -> np.ndarray:
    # code baseline (the beta_baseline line in the released model.py):
    # close to (T-t+2)^-1, but its denominators run from T, not T+1, down to 2.
    # The code changes it further after this line.
    return 1.0 / np.linspace(T, 2, T)
# end def


def ddpm_2020_schedule(T: int, beta_start: float = 1e-4, beta_end: float = 0.02) -> np.ndarray:
    return np.linspace(beta_start, beta_end, T)  # Ho, Jain & Abbeel 2020, Sec. 4
# end def


def alpha_bar(beta_t: np.ndarray) -> np.ndarray:
    return np.cumprod(1.0 - beta_t)  # prod_{s=1..t}(1 - beta_s)
# end def


T = 1000
beta_paper = sohl_dickstein_2015_paper_schedule(T)
beta_code = sohl_dickstein_2015_code_baseline_schedule(T)
beta_ddpm = ddpm_2020_schedule(T)
print(f"paper formula: beta_1={beta_paper[0]:.4f} beta_T={beta_paper[-1]:.2f} alpha_bar_T={alpha_bar(beta_paper)[-1]:.2e}")
print(f"code baseline: beta_1={beta_code[0]:.4f} beta_T={beta_code[-1]:.2f} alpha_bar_T={alpha_bar(beta_code)[-1]:.2e}")
print(f"DDPM:          beta_1={beta_ddpm[0]:.4f} beta_T={beta_ddpm[-1]:.2f} alpha_bar_T={alpha_bar(beta_ddpm)[-1]:.2e}")
# paper formula: beta_1=0.0010 beta_T=1.00 alpha_bar_T=0.00e+00
# code baseline: beta_1=0.0010 beta_T=0.50 alpha_bar_T=9.94e-04
# DDPM:          beta_1=0.0001 beta_T=0.02 alpha_bar_T=4.04e-05
```

The two 2015 schedules end at different places. The **paper's stated formula**, $\beta_t = (T-t+1)^{-1}$, telescopes to $\bar\alpha_t = 1 - t/T$ exactly -- at $t=500$, $T=1000$, that's $\bar\alpha_t = 1 - 500/1000 = 0.500000$ exactly -- so $\bar\alpha_T = 0$ exactly at $t=T$: in the Gaussian kernel this schedule erases a constant fraction $1/T$ of the original signal's variance every step, all the way to nothing. That matches the goal the paper states for the binomial case, "to erase a constant fraction 1/T of the original signal per diffusion step".

The **paper's own released reference implementation** starts from something else: `beta_baseline = 1./np.linspace(self.trajectory_length, 2., self.trajectory_length)`. Its denominators run from $T$ down to $2$, where the paper's $T-t+1$ runs from $T$ down to $1$. The difference is deliberate; the comment above that line says "NOTE 2 below means a fraction ~1/T of the variance will be left at the end of the trajectory". For $T=1000$ this baseline ends at $\bar\alpha_T \approx 9.94\times10^{-4}$ (the print statements above), not at zero. It is close to $\beta_t = (T-t+2)^{-1}$, whose product would telescope to $\bar\alpha_T = 1/(T+1) \approx 9.99\times10^{-4}$, but it is not the same: that formula starts at $1/(T+1)$, the code at $1/T$. That line is only the baseline: the code then adds a perturbation term (zero at the start; a TODO comment says it still has to be added to the trained parameters) and keeps the result between a floor, `min_beta`, which holds `step1_beta=0.001` on the first step, and just under 1, so for $T=1000$ with the perturbation at zero the first step is really $\beta_1 \approx 0.0020$ and the trajectory ends at $\bar\alpha_T \approx 9.92\times10^{-4}$.

So the paper's stated formula and its own released code end at different values: $\bar\alpha_T = 0$ exactly by the text, roughly $1/T$ by the code. The [three inconsistencies listed under Experiments / Results](#three-places-where-the-paper-disagrees-with-itself) are text disagreeing with text; this is text against code, and the code comment shows that the difference is intended. It still matters more than those three for anyone reimplementing this paper: the reimplementation in the [companion audit post]({% post_url 2026-07-22-dpm-mnist-audit %}) runs `1./np.linspace(T, 2, T)`, "as in the reference" -- the code's baseline, not the paper's own stated formula.

![Two line charts side by side: the noise schedule beta_t of the 2015 paper's stated formula, of its released code's baseline and of DDPM's linear schedule, and the signal retained, sqrt(alpha_bar_t), on a log scale, with the stated formula's final zero shown as a cross at the bottom edge](/assets/img/posts/paper-reviews/dpm-beta-schedule.png)
_Same Gaussian forward kernel, three $\beta_t$ schedules (original chart, computed and rendered for this post). The curve labeled "released code, baseline" is `1/linspace(T, 2, T)`, before the changes the full code makes to it. The paper's stated formula and that baseline track each other almost exactly until the last few steps ($\beta_1{=}0.001$ for both), since their denominators never differ by more than 1. In the signal-retained panel both curves cross above DDPM's at $t\approx96$ -- about 9.6% into the trajectory -- and hold more signal than DDPM until the final step. At that step the two 2015 curves split: the stated formula's $\bar\alpha_t$ drops to exactly $0$ (off-scale on this log axis, marked with an $\times$ at the bottom), below DDPM's $\bar\alpha_T \approx 4.04\times10^{-5}$, while the code baseline ends at $\bar\alpha_T \approx 9.94\times10^{-4}$, above it._

Worth flagging: the companion audit post reports a fourth number easy to conflate with these, $\bar\alpha_T \approx 5.5\times10^{-14}$ with 79% of trained timesteps at $\sqrt{\bar\alpha_t} < 0.1$ -- belonging to **none** of the three schedules above. It's what the audited repo's pre-fix code actually ran, `beta = linspace(0.01, 0.05, 1000)`, larger at both ends than DDPM's own schedule and unrelated to either variant of this paper's analytic form.

### 4. The architecture: two pathways, and time is not an input

The image experiments (MNIST, CIFAR-10, dead leaves, bark) share one architecture, described in Appendix D.2.1: two parallel pathways feeding a shared readout, although not every dataset used both (see the caption).

```mermaid
flowchart LR
    IN["Input x^(t)"] --> DP["Dense pathway<br/>(full image vector -> tanh)"]
    IN --> MS["Multi-scale conv pathway<br/>(pool to scales -> conv -> upsample+sum -> soft-relu)"]
    DP --> C1["1x1 conv<br/>(per-pixel feature vector -> tanh)"]
    MS --> C1
    C1 --> Y["Readout y_i in R^2J<br/>split y^mu, y^Sigma"]
    Y --> TB["Temporal bump basis g_j(t)<br/>softmax-normalized Gaussian (Eq. 64)"]
    TB --> ZM["z^mu_i, z^Sigma_i (Eq. 63)"]
    ZM --> MEAN["Mean image mu_i (Eq. 66)<br/>perturbation around forward kernel"]
    ZM --> COV["Covariance image Sigma_ii (Eq. 65)<br/>diagonal"]
```
_Redrawn from the paper's Appendix D.2.1 description of Figure D.1 (original diagram; not reproduced here). The paper states the pathway rule for only two of its four image datasets: for **CIFAR-10**, the dense pathway ran **in parallel with** the multi-scale convolutional pathway; for **MNIST**, it was used **to the exclusion of** the convolutional pathway (so the published MNIST model is effectively a dense/MLP model). Bark and dead leaves aren't stated._

Two things matter for implementation. First, §2.2 flatly states "For all results in this paper, multi-layer perceptrons are used to define these functions" -- directly contradicting the convolutional, multi-scale architecture D.2.1 spends a full page describing (internal inconsistency #2 of three, cataloged below); D.2.1 is the specific, correct source.

Second, the detail most likely to trip up a reimplementation: **the network itself is not a function of $t$.** At each timestep the conv/dense stack runs on $x^{(t)}$ alone, emitting a per-pixel coefficient vector $y_i \in \mathbb{R}^{2J}$ -- no timestep embedding enters the network. Time enters only after the network: through $\beta_t$ in the output equations (Eqs. 65-66, below) and, at the readout, through a fixed, softmax-normalized Gaussian "bump" basis:

$$
z^{\mu}_i = \sum_{j=1}^{J} y^{\mu}_{ij}\, g_j(t), \qquad g_j(t) = \frac{\exp\!\big(-(t-\tau_j)^2 / 2w^2\big)}{\sum_{k=1}^{J} \exp\!\big(-(t-\tau_k)^2 / 2w^2\big)}, \tag{63,64}
$$

with bump centers $\tau_j$ spread across $(0,T)$ and spaced $w$ apart. The same $w$ also sets the width of every bump in Eq. 64, so changing it changes both the spacing and the width. This is a learned-coefficient, fixed-basis interpolation across timesteps. DDPM also shares one network across all $t$, but it gives that network the timestep, as a sinusoidal position embedding added into every residual block. Neither $J$ nor $w$ is given a numeric value in the paper. The released code uses $J=10$ by default, and a bump width of half the spacing between the centers instead of the full spacing.

The mean and diagonal covariance outputs are parameterized as small perturbations around the forward kernel itself, $\Sigma_{ii} = \sigma\big(z^\Sigma_i + \sigma^{-1}(\beta_t)\big)$ and $\mu_i = (x_i - z^\mu_i)(1-\Sigma_{ii}) + z^\mu_i$ (Eqs. 65-66) -- a network outputting all zeros recovers the forward kernel's variance exactly, but not its mean. Eq. 66 then gives $x_i(1-\beta_t)$, while the forward kernel's mean is $x_i\sqrt{1-\beta_t} = x_i(1-\beta_t/2-\ldots)$. For a nonzero $x_i$ the two agree only at $\beta_t = 0$ and $\beta_t = 1$. In between they differ, already in the first-order term: at $\beta_t = 1/2$, which the paper's stated schedule reaches one step before the end, they are $0.5\,x_i$ and about $0.71\,x_i$. The released code does not use Eq. 66 for the mean; it computes `mu = X_noisy*T.sqrt(1. - beta_forward) + mu_coeff*T.sqrt(beta_forward)`, which for a zero network output is exactly the forward kernel's mean.

### 5. Two ideas that later papers picked up

Later papers took up both, and cite this one for them: DDPM (Sec. 3.2) for the entropy bounds, and Dhariwal & Nichol (2021, Sec. 4.1) for the perturbed-Gaussian step behind classifier guidance.

**The entropy bound.** Section 2.6 (Eq. 25) gives an analytic two-sided bound on each reverse step's conditional entropy, purely in terms of the forward process:

$$
H_q(X^{(t)}\mid X^{(t-1)}) + H_q(X^{(t-1)}\mid X^{(0)}) - H_q(X^{(t)}\mid X^{(0)}) \;\le\; H_q(X^{(t-1)}\mid X^{(t)}) \;\le\; H_q(X^{(t)}\mid X^{(t-1)}). \tag{25}
$$

The upper bound comes with a condition: the paper's Appendix A says it "holds without qualification for the binomial distribution, and holds for variance 1 training data for the Gaussian case", so in the Gaussian case the training data has to be scaled to variance 1. DDPM cites this result, with the same condition, for its two fixed choices of reverse variance, $\sigma_t^2 \in \lbrace \beta_t, \tilde\beta_t \rbrace$: "These are the two extreme choices corresponding to upper and lower bounds on reverse process entropy for data with coordinatewise unit variance."

**The step behind classifier guidance.** Section 2.5 shows how to sample from a *perturbed* model $\tilde p(x^{(0)}) \propto p(x^{(0)})\, r(x^{(0)})$, the learned distribution multiplied by a second function $r$, for example a likelihood term for denoising or a delta function on observed pixels for inpainting. If $r$ is smooth enough to count as a small perturbation of each reverse step (§2.5.3), the perturbed Gaussian reverse kernel is approximately (Appendix C, Eq. 62; Table App.1 lists the same kernel):

$$
\tilde p(x^{(t-1)}\mid x^{(t)}) \approx \mathcal{N}\!\Big(x^{(t-1)};\; f_\mu(x^{(t)},t) + f_\Sigma(x^{(t)},t)\, \nabla \log r(x^{(t-1)})\Big|_{x^{(t-1)} = f_\mu(x^{(t)},t)},\;\; f_\Sigma(x^{(t)},t)\Big).
$$

Strip the notation and this says: **shift the reverse-step mean by the covariance times the gradient of $\log r$.** That is, structurally, classifier guidance, where $r$ is a classifier's probability of the target class given the noisy image, $p_\phi(y\mid x_t,t)$, and the same $\Sigma \cdot \nabla \log r$ shift steers sampling toward that class. The technique is commonly cited to Dhariwal & Nichol's 2021 "Diffusion Models Beat GANs," which credits this paper for it: Sohl-Dickstein et al. and Song et al. "show one way to achieve this", and, in Section 4.1, Sohl-Dickstein et al. "show that it can be approximated as a perturbed Gaussian distribution. Here, we review this derivation." So the mechanism is already here in 2015, as an approximation for a sufficiently smooth $r$. Where $r$ can be multiplied with the Gaussian in closed form, as with the delta function on known pixels in the paper's inpainting example, the paper multiplies it in directly instead (§2.5.3).

## Experiments / Results

### Table 1: the log-likelihood lower bound, six datasets

| Dataset | K | K − L_null |
|---|---:|---:|
| Swiss Roll | 2.35 bits | 6.45 bits |
| Binary Heartbeat | −2.414 bits/seq. | 12.024 bits/seq. |
| Bark | −0.55 bits/pixel | 1.5 bits/pixel |
| Dead Leaves | 1.489 bits/pixel | 3.536 bits/pixel |
| **CIFAR-10** | **5.4 ± 0.2 bits/pixel** | **11.5 ± 0.2 bits/pixel** |
| MNIST | see Table 2 | see Table 2 |

_Table 1 (numbers from arXiv v8, Table 1; see Eqs. 13-15 in the paper for the definition of $K$). $$L_{\mathrm{null}}$$ is the log-likelihood of the base distribution $$\pi(x^{(0)})$$ scored on the same data -- the right column is the improvement over that null model. All datasets except Binary Heartbeat were rescaled to unit variance before computing log-likelihood, and CIFAR-10 is the only row carrying an error bar. The paper does not define the bar; its CIFAR-10 run used the released code, which prints a standard error. CIFAR-10 is bold as the highest $K$ of the three bits/pixel rows._

Two caveats. These are differential-entropy-style bounds on unit-variance-rescaled continuous data, so **they are not on the same scale as modern bits/dim figures** on 8-bit discrete pixels (DDPM's $\le 3.75$ bits/dim on CIFAR-10) -- don't compare directly. DDPM's Table 1 ("NLL measured in bits/dim") does list this paper next to its own results, as "Diffusion (original)" at $\le 5.40$; read that row with care, since the 2015 table reports $K$, a lower bound on the log likelihood where higher is better, while in DDPM's column lower is better.

Footnote 3, on the CIFAR-10 row in arXiv v8: "An earlier version of this paper reported higher log likelihood bounds on CIFAR-10. These were the result of the model learning the 8-bit quantization of pixel values... The log likelihood bounds reported here are instead for data that has been pre-processed by adding uniform noise to remove pixel quantization." The superseded numbers, **11.895 / 18.037 bits/pixel**, are the ones printed in the ICML proceedings and in arXiv v3, v4 and v7. They were corrected in v8 (18 November 2015), after the paper was published. **Do not cite 11.895/18.037 as a result of this paper** -- 5.4 ± 0.2 above is the corrected figure.

### Table 2: MNIST and dead leaves against other models

| Model | Log Likelihood |
|---|---:|
| **Dead Leaves** | |
| MCGSM | 1.244 bits/pixel |
| **Diffusion** | **1.489 bits/pixel** |
| **MNIST** | |
| Stacked CAE | 174 ± 2.3 bits |
| DBN | 199 ± 2.9 bits |
| Deep GSN | 309 ± 1.6 bits |
| Diffusion | 317 ± 2.7 bits |
| Adversarial net | 325 ± 2.9 bits |
| Perfect model | 349 ± 3.3 bits |

_Table 2 (numbers from arXiv v8, Table 2). Dead leaves uses identical train/test data to Theis et al. 2012, so the MCGSM row is a like-for-like comparison and the paper's clearest state-of-the-art claim (bold: 1.489 vs. 1.244 bits/pixel). MNIST numbers are Parzen-window estimates, computed with the code released alongside Goodfellow et al. 2014's GAN paper, converted to bits. The ICML proceedings print other MNIST values, also labeled bits and smaller by a factor of about $\ln 2$ (Diffusion: 220 there, 317 here), and have no "Perfect model" row._

The MNIST block deserves a second look: the diffusion model is *not* the best row, beating Deep GSN but sitting below "Adversarial net" (317 vs. 325 bits). The last row is different in kind: **"Perfect model," 349 ± 3.3 bits, is not a model at all.** It "was computed by applying the Parzen code to samples from the training data", so it is a reference point for the estimator, not a ceiling on what a model can score. Theis et al. ([2015](https://arxiv.org/abs/1511.01844), Table 1) show this directly: under Parzen-window estimates on MNIST, samples from a simple $k$-means model score higher than samples from the true distribution.

### Three places where the paper disagrees with itself

1. **The $\beta$-learning target** (Method §3, above). Table App.1 lists the Gaussian training target as $\beta_{1\ldots T}$; §2.4.1's prose is more specific and says only $\beta_{2\ldots T}$ is learned, with $\beta_1$ fixed "to prevent overfitting." The prose is the more authoritative statement.
2. **"Multi-layer perceptrons," except when they're convolutions** (Method §4, above). §2.2 says all reported results use MLPs to define $f_\mu$/$f_\Sigma$/$f_b$; Appendix D.2.1 describes a genuinely convolutional, multi-scale architecture. D.2.1 wins -- the specific, detailed description beats the paper's own loose summary.
3. **The binomial base rate: 0.5 in the table, 0.2 in the appendix -- and the arithmetic shows which one fits Table 1.** Table App.1 states the binomial base distribution is $B(x^{(T)}; 0.5)$. Appendix D.1.2, describing the binary-heartbeat experiment, initializes at $p(x_i^{(T)}=1) = 0.2$, "the same mean activity as the data." Table 1's own numbers show which one the heartbeat result used. Table 1 reports, for Binary Heartbeat, $K = -2.414$ and $K - L_{\mathrm{null}} = 12.024$ bits/sequence, so $L_{\mathrm{null}} = -14.438$ bits/sequence. The sequences are 20 bits long, and $H(0.2) = -0.2\log_2 0.2 - 0.8\log_2 0.8 = 0.72193$ bits, so twenty independent bits at that rate cost

$$
20 \times H(0.2) = 20 \times 0.72193 = 14.4386 \text{ bits} \;\approx\; -L_{\mathrm{null}} = 14.438.
$$

The two agree to within the rounding of the table's entries. Twenty independent Bernoulli($0.5$) bits would cost exactly 20 bits, which does not fit. So the heartbeat result uses 0.2, as Appendix D.1.2 says, and the 0.5 of Table App.1 does not describe that experiment. (The paper's own prose description of this initialization, "with identical mean activation rate to the training data," is present in the LaTeX source but commented out of the published PDF -- the appendix's 0.2 is the only place the value appears in print.)

### The two conditional demonstrations

The paper demonstrates multiplication by a second distribution (§2.5) twice: on CIFAR-10 (Figure 3), holdout images corrupted with Gaussian noise at SNR = 1 are run through the perturbed reverse chain to produce a **sample** from the posterior over denoised images -- an actual draw, not a MAP estimate or conditional mean; and on bark textures (Figure 5, Lazebnik et al. 2005), a 100×100 center region replaced with isotropic Gaussian noise is inpainted the same way, $r(x^{(0)})$ a delta function on known pixels and a constant on missing ones (the exact-multiplication case §2.5.3 covers cleanly). Neither case needs Eq. 62 in the released code: [`sampler.py`](https://github.com/Sohl-Dickstein/Diffusion-Probabilistic-Models/blob/master/sampler.py) (function `diffusion_step`) multiplies the two Gaussians in closed form for denoising, and for inpainting it sets the known pixels to their values with zero variance. Neither figure is reproduced here for the licensing reasons noted at the top.

---

## Conclusion & Insight

This paper reads, eleven years later, less like "one interesting idea" and more like a blueprint built out piece by piece by other people -- the forward/reverse Gaussian process, the per-step KL objective, the entropy bounds, and the guidance mechanism are all here in 2015 form, and the later work says so: DDPM cites this paper for the diffusion model, its variational bound and the entropy bounds, and Dhariwal & Nichol for the guidance step.

### Strengths

- **The core argument is genuinely elegant.** Restricting the forward process to a simple form, and arguing the reverse can share that form (Feller's small-step result), sidesteps the "train a good inference network" problem VAEs wrestle with -- by construction, not regularization.
- **The math is more complete than it gets credit for.** The variational bound (Eqs. 10-15), the entropy bounds (Eq. 25), and the guidance mechanism (Eq. 62) are all derived in the appendices, the guidance step explicitly as an approximation.
- **It's honest about being a lower bound.** Table 1 reports the bound $K \le L$, not the likelihood itself.
- **The correction (footnote 3) is a good look, not a bad one.** Correcting a measurement artifact after publication, in arXiv v8, with a footnote explaining what happened, is rigor a lot of papers skip.

### Limitations

- **No dedicated limitations section, no algorithm box.** The limitations below come from scattered caveats in the paper and from my own reading.
- **Cost scales linearly with trajectory length**, and the paper's own flexibility argument (smaller $\beta$ needs a longer trajectory) works directly against sampling speed -- $T-1$ sequential network evaluations per sample, so 999 for MNIST, CIFAR-10, and dead leaves ($T=1000$) and 499 for bark ($T=500$), with no shortcut available (this predates DDIM-style step-skipping by five years).
- **The MNIST numbers are Parzen-window estimates**, which Theis et al. (2015) argue "should be avoided for evaluating generative models, unless the application specifically requires such a loss function", and the printed values changed between versions of this paper.
- **Key hyperparameters are missing from the paper.** $J$ and $w$ of the bump basis are never given numeric values; nor are parameter counts, learning rates, batch sizes, or wall-clock time for any image experiment. The released code has defaults for some of them ($J$, the bump width, the learning rate and the batch size).
- **Internal inconsistencies**, cataloged above, mean the paper can't quite be read as an unambiguous spec -- Table App.1 and the prose disagree twice, and one number (0.2 vs. 0.5) takes arithmetic on Table 1 to settle.

### Open Questions / My Take

The implementer's-seat framing of this review comes from [the companion audit]({% post_url 2026-07-22-dpm-mnist-audit %}): its reimplementation still doesn't produce recognizable MNIST digits from pure noise, even after fixing the missing-forward-posterior defect this paper's Eq. 15 is built around, though the denoiser itself beats a constant baseline at $t=100$ and $t=300$, but not at $t=600$ (see that post for the full picture). That gap isn't evidence against anything in this paper -- rereading it closely mainly surfaced more places a from-scratch implementation can silently diverge than expected: the bump-basis time-conditioning, the exact $\beta$ schedule, the two-pathway architecture, the $\beta_1$ edge case.

What I'd want to see next: a from-scratch, paper-faithful (not DDPM-flavored) reimplementation reporting the same unit-variance-rescaled bits/pixel numbers this paper reports, so the 5.4 ± 0.2 CIFAR-10 and 1.489 dead-leaves figures above are checkable against a modern run rather than only against the paper's own 2015-era Theano code. I'm not aware of anyone who has done that.

## Resources

- **Companion post** -- [the implementer's audit: what a broken reimplementation of this exact paper looked like from the inside]({% post_url 2026-07-22-dpm-mnist-audit %})
- **Paper** -- Sohl-Dickstein, Weiss, Maheswaranathan & Ganguli, *Deep Unsupervised Learning using Nonequilibrium Thermodynamics*, ICML 2015 ([arXiv:1503.03585](https://arxiv.org/abs/1503.03585))
- **Reference implementation** -- [Sohl-Dickstein/Diffusion-Probabilistic-Models](https://github.com/Sohl-Dickstein/Diffusion-Probabilistic-Models) (Theano/Blocks)
- **Korean review** -- 최민서, ["Deep Unsupervised Learning using Nonequilibrium Thermodynamics" 논문 리뷰](https://outta.tistory.com/109), OUTTA AI Tech Blog, 2025-01-03
- **Successor** -- Ho, Jain & Abbeel, *Denoising Diffusion Probabilistic Models*, NeurIPS 2020 ([arXiv:2006.11239](https://arxiv.org/abs/2006.11239)) -- keeps this paper's forward kernel and variational bound (reweighted for its best sample quality); fixes $\beta$ (footnote 2 had suggested a fixed schedule); replaces the learned reverse variance with two fixed choices and cites this paper's entropy bounds for them (Eq. 25, for unit-variance data); reparameterizes the mean as noise prediction
- **Related** -- Dhariwal & Nichol, *Diffusion Models Beat GANs on Image Synthesis*, NeurIPS 2021 ([arXiv:2105.05233](https://arxiv.org/abs/2105.05233)) -- the paper usually credited for classifier guidance; its Section 4.1 reviews this paper's derivation (Eq. 62) and says so
