---
title: "Troubleshooting Visitor Counter Integration in Jekyll Chirpy"
description: "Integrating a Busuanzi visitor counter into Jekyll Chirpy and getting it past CI/CD checks."
date: 2025-11-26 17:00:00 +0900
categories: [Development, Jekyll]
tags: [jekyll, chirpy, troubleshooting, ci-cd]
author: seoultech
image:
  path: assets/img/posts/visitor-counter/final-counter.webp
  alt: Final Visitor Counter Design
---

## Introduction

After migrating to the Jekyll Chirpy theme, one of the first requested features was a **Visitor Counter**. While it seems like a simple addition, integrating it seamlessly into the theme while maintaining stability and passing CI/CD checks required several iterations of troubleshooting. This post documents that journey. The symptoms were broken badge icons, a deployment workflow that failed, and a counter that sat off-center.

> **Environment:** this post gives no versions for the original incidents. This blog's pinned GitHub Pages build today is Jekyll 4.4 · jekyll-theme-chirpy 7.4 · html-proofer 5.2 · Ruby 3.3 on GitHub's `ubuntu-latest` runner. Busuanzi itself is an external, unversioned hosted script.
{: .prompt-info }

> **Update (2026-12).** This post called the script counter more reliable than an image badge, but it also depends on a hosted service. It also said that HTML-Proofer failed to validate the `//` URL; HTML-Proofer rejects such script URLs by rule. The final snippet now keeps a last known total.
{: .prompt-info }

## Problem 1: Broken Icons and Slow Loading With an Image Badge

### Symptom
- **Expected:** the Hits image badge loads and shows the visitor count.
- **Actual:** we frequently encountered the three problems listed below.
- **Reproduction:** this post gives no steps. By the Root Cause below, the badge breaks when the hosted service is down or its name does not resolve.
- **Environment:** see the environment note in the Introduction.

Initially, we attempted to use **Hits** (hits.seeyoufarm.com), a popular image-based badge service. However, we frequently encountered:
- Broken image icons
- DNS resolution errors (`DNS_PROBE_FINISHED_NXDOMAIN`)
- Slow loading times

### Root Cause
Image-based counters rely entirely on the uptime of the external service. If the service goes down or has DNS issues, the badge breaks, making the blog look unprofessional.

### Solution
We switched to **Busuanzi (不蒜子)**, a lightweight script-based visitor counter.
- **Pros:** Text-based (allows custom styling) and no broken-image icon when the service fails.
- **Cons:** No "Today/Yesterday" counts: the script fills only site views, page views and site visitors. So we focused on "Total Views".

> **Caveat:** Busuanzi is an external third-party script, so it carries the usual privacy and availability trade-offs. Every page load calls out to a service you don't control, which can go down, slow your page, or be blocked in some networks, and visitor data passes through that third party. If those concerns matter to you, consider self-hosting the counter or using a privacy-friendly analytics option instead.
{: .prompt-warning }

**Lesson:** A hosted counter depends on its service, whether it is a badge or a script; the script only fails differently. [This script](https://busuanzi.ibruce.info/busuanzi/2.3/busuanzi.pure.mini.js) writes the number only when an answer arrives, does not retry, and hides the box only if its own callback throws. So the box stays as it was when the endpoint answers 502 (it did to 2 of 15 test requests, sent with a normal `Referer`, on 2026-12-24) or when a blocker stops the request (block lists such as [EasyPrivacy](https://easylist.to/easylist/easyprivacy.txt) contain the domain). With an empty span only the label is left; a stored value stays on screen.

## Problem 2: HTML-Proofer Fails the Deployment Workflow

### Symptom
After adding the Busuanzi script, the GitHub Actions deployment workflow failed. HTML-Proofer reported two distinct problems:

```text
HTML-Proofer found errors:
  *  linking to internal hash #busuanzi_value_site_pv
  *  ...
```

The two symptoms were:
1. **Internal hash error**
2. **Protocol-relative script URL**

For the script URL, HTML-Proofer 5.2.1 reports:

```text
script link //busuanzi.ibruce.info/busuanzi/2.3/busuanzi.pure.mini.js is a protocol-relative URL, use explicit https:// instead
```

### Root Cause
**Internal hash error:** Our markup contained an anchor that linked to `#busuanzi_value_site_pv`. HTML-Proofer's internal-hash check only verifies that *some* element on the rendered page carries a matching `id`/`name` attribute — the element's content is irrelevant, so even an empty `<span id="busuanzi_value_site_pv">` passes (Busuanzi writes only the count *text* into that span; the span and its ID are authored in the static HTML, not injected at runtime). The flag meant the ID simply wasn't present in the static HTML of the page being scanned — the anchor pointed at an element that isn't rendered on that page.

**Protocol-relative script URL:** The script was added using a protocol-relative URL, which HTML-Proofer rejects. The underlying issue causing the protocol-relative error was the `//` prefix on the script source:
```html
<script src="//busuanzi.ibruce.info/..."></script>
```
HTML-Proofer's [script check](https://github.com/gjtorikian/html-proofer/blob/v5.2.1/lib/html_proofer/check/scripts.rb#L16-L20) rejects protocol-relative URLs like this one even with the `--disable-external` flag that the CI pipeline uses.

### Solution
We resolved the internal hash error by removing the explicit anchor link to the runtime-populated `#busuanzi_value_site_pv` element.

For the script, we explicitly specified the HTTPS protocol to ensure it's treated as a valid external resource:

```html
<!-- Before -->
<script src="//busuanzi.ibruce.info/..."></script>

<!-- After -->
<script src="https://busuanzi.ibruce.info/..."></script>
```

**Lesson:** Don't anchor-link to an ID that isn't rendered in the static HTML of the scanned page (htmlproofer's hash check looks for the `id`/`name` attribute, not the element's content), and give htmlproofer explicit `https://` URLs — it rejects a protocol-relative (`//`) script URL like this one even under `--disable-external`.

## Problem 3: The Counter Sits Off-Center in the Sidebar

### Symptom
When we placed the visitor counter in the sidebar footer (`.sidebar-bottom`), it appeared slightly off-center to the right.

### Root Cause
Inspecting the `_sass/layout/_sidebar.scss` file revealed asymmetric padding in the container:

```scss
.sidebar-bottom {
  padding-left: 2rem;   // Left padding is larger
  padding-right: 1rem;
}
```
This design is intentional for the alignment of the mode toggle and social icons, but it breaks the centering of a full-width element like our counter.

### Solution
We moved the visitor counter **outside** of the `.sidebar-bottom` container and applied Flexbox centering directly:

```html
<!-- Before -->
<div class="sidebar-bottom ...">
  <!-- Counter Content, Mode Toggle & Social Icons -->
</div>

<!-- After -->
<div class="w-100 d-flex justify-content-center mb-2">
  <!-- Counter Content -->
</div>

<div class="sidebar-bottom ...">
  <!-- Mode Toggle & Social Icons -->
</div>
```

**Lesson:** A theme container can have intentional asymmetric padding — to center a full-width element, move it out of that container and apply your own flex centering.

## Problem 4: The First Counter Design Lacked Clarity

### Symptom
The initial design used a simple eye icon and text, which felt outdated ("not cool") and lacked clarity.

### Root Cause
Beside an eye icon and text, the first design showed two competing counts, "Total Visitors" and "Total Views", which cluttered it.

### Solution
We modernized the design using **Glassmorphism** and clear labeling:

1.  **Pill Design:** Rounded corners (`border-radius: 12px`) with a semi-transparent background.
2.  **Visuals:** Replaced the eye icon with a chart line icon (`fas fa-chart-line`) for a more analytical feel.
3.  **Simplification:** Removed the "Total Visitors" (UV) count to focus solely on "Total Views" (PV), reducing clutter.

**Final Code Snippet:**
```html
<div id="busuanzi_container_site_pv" style="...">
  <i class="fas fa-chart-line" style="color: #2d9da8;"></i>
  <span style="opacity: 0.8;">Total Views</span>
  <span id="busuanzi_value_site_pv" class="fw-bold" style="color: #2d9da8;">3554+</span>
</div>
```

The count span holds this blog's last known total (use your own), so a failed or blocked request shows an old number instead of an empty label. The stored value does not update by itself; change it by hand.

**Lesson:** Show one clear metric (Total Views) with a legible label and icon rather than several competing counters — less clutter, clearer signal.

## Conclusion

What started as a simple badge addition turned into a lesson in **layout mechanics**, **CI/CD constraints**, and **UI design**. The result is an aesthetically pleasing visitor counter that integrates cleanly with the Chirpy theme's dark mode.

**Key Takeaways:**

1. When modifying a strict theme like Chirpy, always check the underlying Sass for layout constraints and verify your changes against the CI/CD pipeline.
2. A hosted counter depends on its service, whether it is a badge or a script.
3. Give HTML-Proofer explicit `https://` script URLs, and do not anchor-link to an ID that the scanned page does not render in its static HTML.
4. To center a full-width element, move it out of a container with asymmetric padding and apply your own flex centering.
5. Show one clear metric with a legible label and icon rather than several competing counters.
