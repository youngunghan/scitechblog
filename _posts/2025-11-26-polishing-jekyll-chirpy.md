---
title: "Polishing Jekyll Chirpy: Fixing UI Glitches and Content Visibility"
description: "Fixing small UI glitches and content-visibility issues while polishing a Jekyll Chirpy blog."
date: 2025-11-26 18:00:00 +0900
categories: [Development, Jekyll]
tags: [jekyll, chirpy, troubleshooting, markdown]
author: seoultech
image:
  path: assets/img/posts/polishing/badges-fix.webp
  alt: "Placeholder badges: in a paragraph two of them overlap and two drift apart; in a flex div the gaps are equal"
---

## Introduction

Beyond the major migration tasks and the visitor counter saga, refining a blog involves solving numerous small but annoying issues. This post details three specific "polishing" problems encountered during the setup of this blog and how they were resolved. The symptoms were a post that did not appear, badges that overlapped, and menu links of the old site that led to 404 pages.

> **Environment:** this post gives no versions for the three incidents. The site's build today is Jekyll 4.4.1 · jekyll-theme-chirpy 7.4.1 · html-proofer 5.2.1 · Ruby 3.3 on GitHub's `ubuntu-latest` runner.
{: .prompt-info }

> **Update (2026-12).** The diagnostic steps used to include `bundle exec jekyll console`, which is not a built-in Jekyll command; they now use the verbose build log. The conclusion also no longer names future dates as the cause of the missing post. The badge section blamed Markdown for the overlap; the cause is a theme rule that centers each image in a paragraph on its own.
{: .prompt-info }

## Problem 1: The "Missing" Blog Post

### Symptom
After writing a detailed migration guide, I pushed the changes to GitHub. The build passed, but the post simply **refused to appear** on the homepage or in the archives. It was as if the file didn't exist.

- **Expected:** after a passing build, the post appears on the homepage and in the archives.
- **Actual:** it did not appear there.
- **Reproduction:** the incident record gives no reproducible sequence and does not establish the cause.
- **Environment:** this post gives no versions for the incident; the note in the Introduction names the site's build today.

### Root Cause
The original incident record does **not** establish the root cause. Jekyll does hide future-dated posts by default, so I initially suspected the front matter date:
```yaml
date: 2025-11-26 ...
```

However, the recorded timestamp was already in the past relative to the relevant build, and the Git history shows that the year was later set back to 2025. That evidence does not support a future-date diagnosis. The actual cause could have been an earlier unrecorded front matter state, build cache, branch mismatch, filename/date parsing, or another transient deployment condition. A failed link check is also possible: it stops the deployment even when the Jekyll build passes, and the commit right after the one that added the guide fixed HTML-Proofer errors in it.

### Solution
The durable fix is a diagnostic sequence rather than changing the year until the post appears:

```bash
log=$(mktemp)                                    # a private file outside the site folder
bundle exec jekyll build --verbose --trace > "$log" 2>&1
grep '_posts/.*blog-migration' "$log"            # use part of the missing post's file name
ls _site/posts/ | grep 'blog-migration'          # was a folder written for it?
bundle exec jekyll doctor
```

Keep the log outside the site folder. Jekyll copies files it does not exclude into `_site`, and this log contains local paths and the file names of unpublished posts.

In the verbose log, a post that Jekyll found in `_posts` has a `Reading:` line. Two common cases look like this:

- **Future-dated post:** the log also says `Skipping: _posts/... has a future date`, and there is no folder for it in `_site/posts/`. Building with [`--future`](https://jekyllrb.com/docs/configuration/options/) writes it.
- **`published: false`:** there is the `Reading:` line but no `Skipping:` line, and again no folder. Building with [`--unpublished`](https://jekyllrb.com/docs/configuration/options/) writes it.

Check whether the deploy job ran, the build's branch and commit, YAML parsing, `_posts/YYYY-MM-DD-...` filename, `date` with timezone, `published`/`hidden` flags, and whether `--future` changes the result. Clear `.jekyll-cache` only after preserving the failing state and logs.

**Lesson:** Jekyll's future-date rule is a useful check, not a root cause without timestamp evidence. Record the failing build commit and check what the build read and wrote before assigning causality.

## Problem 2: Overlapping Badges in "About" Page

### Symptom
In the "About" page, I wanted to display a row of technical proficiency badges (Shields.io).
Using standard Markdown syntax:
```markdown
![Python](...) ![C](...)
```
Resulted in badges that were either:
- Squashed together with little or no spacing
- Wrapped unpredictably
- Overlapping vertically on smaller screens

### Root Cause
The cause is the theme, not Markdown. Chirpy wraps an image in a popup link and centers every such link that sits directly in a paragraph, with `left: 50%` and `transform: translateX(-50%)`. Each badge therefore moves by its own amount, which depends on its width, and the gap between two neighbors becomes `whitespace + (left width - right width) / 2`. A badge that is clearly wider than the one before it overlaps it, and a narrower one drifts away. In a rebuild of the old badge rows, TensorFlow (91 px wide) covered the last 7 px of PyTorch (71 px), while C (35 px) stood 19 px away from Python (67 px). The vertical overlap in the list above did not occur in the rebuild. Line breaks are set before the theme's `left` and `transform` shift a badge, so the shift cannot change where the row wraps ([CSS Transforms](https://www.w3.org/TR/css-transforms-1/#transform-rendering): like a relative offset, a transform does not affect the flow of the surrounding content). `<img>` tags inside a `<p>` behave exactly like Markdown images.

### Solution
I switched to raw HTML to control the layout precisely:
1.  Used `<img>` tags instead of Markdown syntax (this alone does not change the spacing).
2.  Added non-breaking spaces (`&nbsp;`) for more horizontal spacing. They widen every gap by about 7 px, which hides most of the overlap but leaves the gaps uneven.
3.  Wrapped them in a `<div>` or `<p>` with specific alignment classes if needed. Of the two, only the `<div>` avoids the centering, because the theme's rule applies to images directly inside a `<p>`.

**Quick fix:** chain non-breaking spaces between the images.

```html
<img src="..." alt="Python"/>
&nbsp;
<img src="..." alt="C"/>
```

**Recommended:** wrap the badges in a flex container and control spacing with CSS `gap`. This is more consistent and responsive than chaining `&nbsp;`. Use a `<div>` for the container: in a flex `<p>`, the theme still shifts every badge.

```markdown
<!-- Before: Markdown images -->
![Python](...) ![C](...)

<!-- After: a flex div -->
<div class="badge-row">
  <img src="..." alt="Python"/>
  <img src="..." alt="C"/>
</div>
```

```css
.badge-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: center;
}
```

*Note: To keep Markdown images, give each badge the theme's [`normal` class](https://chirpy.cotes.page/posts/write-a-new-post/#position), as in `![Python](...){: .normal }`. It switches the centering off, so the gap is only the whitespace between the badges (about 3 px).*

**Lesson:** Look at what the theme does to images before blaming Markdown. For a badge row, use a flex `<div>` with CSS `gap`; chaining `&nbsp;` is only a quick fix.

## Problem 3: Broken Menu Links in the Legacy WENIVLOG Site

### Symptom
Before the migration was complete, the menu links of the old **WENIVLOG** site stopped working and led to 404 pages. This incident belongs to the legacy source site, not to Chirpy's current navigation implementation.

### Root Cause
This was a classic **regression** in the old WENIVLOG configuration.
1.  We initially fixed paths in WENIVLOG's `local_blogMenu.json` to include its GitHub Pages repository prefix.
2.  During an unrelated rollback, that JSON file reverted to root-relative paths.
3.  A project site hosted below `username.github.io/repo-name` then resolved those paths against the domain root instead of the project subpath.

The current Chirpy repository has no `local_blogMenu.json`. Chirpy builds its sidebar from `_tabs/` front matter and the site's `baseurl`, so searching this repository's history for that legacy JSON fix will not find it.

### Solution (Historical)
For my old deployment, I re-applied the repository prefix in the JSON configuration. The entries below illustrate the change (`repo-name` stands for the repository). They assume code that requests `download_url` exactly as written. Since [February 2024](https://github.com/weniv/weniv_blog/commit/3b0549f4d5a456c250cb12cb42c8f9b9e8204626), WENIVLOG adds the repository name itself on a deployed site that uses this JSON file, so a newer copy must not have the prefix here.

**Before (my deployment, broken):**

```json
{ "name": "about.md", "download_url": "/menu/about.md" }
```

**After (my deployment, fixed):**

```json
{ "name": "about.md", "download_url": "/repo-name/menu/about.md" }
```

For Jekyll/Chirpy, do not reproduce this with hard-coded JSON links. Set `url` and `baseurl` in `_config.yml`, keep navigation pages in `_tabs/`, and use Jekyll's [`relative_url` filter](https://jekyllrb.com/docs/liquid/filters/) for custom internal links when a template does not already handle the base URL:

{% raw %}
```liquid
{{ '/categories/' | relative_url }}
```
{% endraw %}

**Lesson:** Project-site URLs need base-path-aware generation. The JSON edit was a WENIVLOG-era fix; Chirpy should derive the prefix from `baseurl`.

## Conclusion

Building a polished tech blog is an iterative process — "it works on my machine" is rarely the end of the story.

**Key Takeaways:**

1. **Content visibility**: I did not establish why my post was missing. Check what the build read and wrote before blaming the date: future-dated posts (`date`, `timezone`, `future`) are only one of the things that can hide a post.
2. **Layout**: use a flex `<div>` for multi-image rows like badges, because the theme centers every image in a paragraph on its own.
3. **Regressions**: distinguish fixes in the legacy platform from the current implementation, and generate subpath-aware URLs from one `baseurl` setting.
