---
title: "[Troubleshooting] Jekyll Blog Image Path & HTMLProofer Errors (Double Baseurl)"
date: 2025-11-30 11:30:00 +0900
categories: [Blogging, Troubleshooting]
tags: [jekyll, chirpy, htmlproofer, github-pages, ci-cd]
description: "Resolving the 'internal image does not exist' error caused by double baseurl duplication in Jekyll Chirpy theme."
image:
  path: assets/img/posts/troubleshooting/thumbnail.png
  alt: Troubleshooting Log
author: seoultech
---

## Introduction

While migrating my algorithm solutions to this Jekyll (Chirpy theme) blog, I encountered a persistent error in the CI/CD pipeline. `htmlproofer`, which checks for broken links and images, kept failing with a strange error:

```text
internal image /scitechblog/scitechblog/assets/img/posts/algo/leetcode.png does not exist
```

Notice the **double baseurl** (`/scitechblog/scitechblog/`). This post documents the troubleshooting process, the root cause, and the solution.

> **Environment:** Jekyll 4.4.1 · jekyll-theme-chirpy 7.4.1 · html-proofer 5.2.1 · Ruby 3.3 (this blog's pinned GitHub Pages build, rechecked in December 2026). The exact path behavior is tied to the theme/`baseurl` handling in these versions.
{: .prompt-info }

> **Update (2026-12).** An earlier version recommended `relative_url` for image paths. In Chirpy that doubles the `baseurl`, because the theme already adds it to local image paths. The Liquid code examples were also missing from the published page.
{: .prompt-info }

## The Problem

My blog is hosted on GitHub Pages with a project url: `https://youngunghan.github.io/scitechblog`.
Therefore, the `baseurl` is set to `/scitechblog` in `_config.yml`.

When I added images to my posts, I initially tried two approaches:

1.  **Absolute Path in Markdown**: `path: /scitechblog/assets/img/...`
2.  **Relative Path + HTML Logic**: `path: /assets/img/...` and using `relative_url` filter in Liquid.

Both approaches resulted in the same error: **Double Baseurl**.
The generated HTML looked like this:
`<img src="/scitechblog/scitechblog/assets/img/..." ...>`

This meant that the `baseurl` was being applied twice: once by me (typed into the path, or added by `relative_url`), and once more by the theme.

## Root Cause Analysis

I investigated the `_layouts/home.html` file, which renders the post previews.

{% raw %}
```liquid
<!-- _layouts/home.html (Simplified) -->
{% assign src = post.image.path %}
<img src="{{ src }}" ...>
```
{% endraw %}

At first glance, it looks like raw output. The `baseurl` is added later, by theme code (an include, not a plugin) in the Chirpy 7.4.1 files this blog uses:

- [`_layouts/default.html`](https://github.com/cotes2020/jekyll-theme-chirpy/blob/v7.4.1/_layouts/default.html) passes the page content through [`_includes/refactor-content.html`](https://github.com/cotes2020/jekyll-theme-chirpy/blob/v7.4.1/_includes/refactor-content.html).
- That include rewrites the `src` of local images with [`_includes/media-url.html`](https://github.com/cotes2020/jekyll-theme-chirpy/blob/v7.4.1/_includes/media-url.html), which adds the media subpath and `site.baseurl`.
- [`_layouts/home.html`](https://github.com/cotes2020/jekyll-theme-chirpy/blob/v7.4.1/_layouts/home.html) and [`_layouts/post.html`](https://github.com/cotes2020/jekyll-theme-chirpy/blob/v7.4.1/_layouts/post.html) do not call that include for `image.path`. They print a plain `<img>`, and `default.html` rewrites it afterwards in the same way.

The [Jekyll filters docs](https://jekyllrb.com/docs/liquid/filters/) say that `relative_url` prepends `baseurl` to the input. That is what you want for links (`href`), but for the images of a Chirpy post, cover or body, it is one time too many. A test build of this blog gave these results (`baseurl` is `/scitechblog`). Each line of the post body below is followed by the generated `src`:

{% raw %}
```text
![a](/assets/img/x.png)
  src: /scitechblog/assets/img/x.png

![b]({{ '/assets/img/x.png' | relative_url }})
  src: /scitechblog/scitechblog/assets/img/x.png

![c](/scitechblog/assets/img/x.png)
  src: /scitechblog/scitechblog/assets/img/x.png
```
{% endraw %}

1.  **Theme Logic**: The theme adds `baseurl` to local image paths after the page content is rendered.
2.  **Conflict**: When I manually added `/scitechblog` in the Markdown front matter, the path already carried the `baseurl`. When the theme then prepended `baseurl` again, the result was `/scitechblog/scitechblog/...`.
3.  **Same with `relative_url`**: Even on a clean root-relative path, the filter adds `baseurl` and the theme adds it a second time.

## The Solution

The solution was counter-intuitive: **Do less.**

I reverted all my "fixes" in the HTML and Markdown files.

### 1. Revert HTML
I restored `_layouts/home.html` to its original state, removing any `relative_url` filters or manual `baseurl` appending logic.

### 2. Clean Markdown Paths
I updated all Markdown files to use **relative paths without a leading slash**:

```yaml
image:
  path: assets/img/posts/algo/leetcode.png
```

In the post body, write images as `/assets/img/...`. The theme adds `baseurl` in both places.

### 3. Layout Adjustment (Fork-Specific Workaround)
However, I still had missing thumbnails with the relative paths, which I noticed on pagination pages (e.g., `/page2/`). So I added one line to my fork's `_layouts/home.html` that forces a leading slash:

{% raw %}
```liquid
<!-- _layouts/home.html -->
{% assign src = '/' | append: src | replace: '//', '/' %}
<img src="{{ src }}" ...>
```
{% endraw %}

This turns `assets/img/...` into `/assets/img/...`, and the theme then adds `/scitechblog` once. Looking back, the line is not needed: `media-url.html` adds the leading slash itself, and building the blog with and without the line gives the same thumbnail URLs on the home and pagination pages. The line would also break a thumbnail hosted elsewhere, because `https://…` becomes `/https:/…`.

It is a change in my fork, not a rule for Jekyll. On a Chirpy site, give images a plain path and let the theme add `baseurl`.

## Comparison: Original vs. Fork

I created this blog by forking [jekyll-theme-chirpy](https://github.com/cotes2020/jekyll-theme-chirpy).

-   **Original Repo**: Designed to be generic. It expects plain image paths and adds `baseurl` itself.
-   **My Fork**: In my attempt to customize and "fix" things for my specific `baseurl`, I broke the standard behavior.

**Key Takeaway**: When using a robust theme like Chirpy, trust its default behavior first. Manually forcing paths often leads to conflicts with the theme's own path handling.

## Conclusion

If you encounter "double baseurl" errors in Jekyll:
1.  Check if you are manually adding `baseurl` in Markdown.
2.  In Chirpy, write images as plain paths (`assets/...` in front matter, `/assets/...` in the body). Do not add `relative_url` to them.
3.  Use `relative_url` for links (`href`), where the theme does not add `baseurl` for you.

Now, my CI/CD pipeline passes with **0 errors** (at the time of this fix)!
