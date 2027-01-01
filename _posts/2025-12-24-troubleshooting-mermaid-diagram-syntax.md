---
title: "[Troubleshooting] Mermaid Diagram Syntax Errors in Markdown PDF Export"
date: 2025-12-24 13:15:00 +0900
categories: [Development, Troubleshooting]
tags: [mermaid, markdown, pdf, vscode, diagram]
description: "Angle brackets in a Mermaid label can break a VS Code Markdown PDF export, because the diagram goes into HTML unescaped. Write #lt; and #gt; instead."
image:
  path: assets/img/posts/troubleshooting/mermaid_thumbnail.webp
  alt: Mermaid Diagram Troubleshooting
author: seoultech
---

## Introduction

While documenting API test scenarios with Mermaid flowcharts, I encountered a frustrating issue. Some diagrams rendered perfectly, while others showed the dreaded `Syntax error in text`.

The diagrams looked nearly identical.

> **Update (2026-12).** Earlier versions of this post called the cause unknown and said the Markdown PDF extension bundles its own Mermaid. The cause is that the diagram source is read as HTML, and the extension loads Mermaid from a URL.
{: .prompt-info }

## The Problem

- **Expected:** the export shows the diagram.
- **Actual:** it shows `Syntax error in text` instead, in my export pipeline and on the rebuilt export page described under Environment.
- **Reproduction:** render either of the two diagrams below on that page.
- **Environment:** the error below names Mermaid 11.12.2; this post does not give the version of the extension that made the original export. The two diagrams below were checked with Mermaid 11.12.2 and 13.0.0 on an export page rebuilt from the `template.html` and code-block callback of the Markdown PDF extension 2.2.0, in headless Chrome 161 on Linux.

The failing diagrams showed this error:

```text
Syntax error in text
mermaid version 11.12.2
```

Some response messages with angle brackets failed:

```text
flowchart LR
    A[API]
    T([Tester])

    A -. "200(rows=<row>)" .-> T
    A -. "200(rows=<unchanged>)" .-> T
```

This one also failed consistently in my Markdown-PDF (Puppeteer/HTML) export pipeline:

```text
flowchart LR
    ML[Meta Listing API]
    T([Tester])

    ML -. "200(rows=<meta-value>)" .-> T
```

## Root Cause Analysis

The Markdown PDF extension builds an HTML page and puts your diagram source, [unescaped](https://github.com/yzane/vscode-markdown-pdf/blob/2.2.0/src/utils.ts#L429-L434), into `<div class="mermaid">`. The browser parses that page first. It reads `<row>` as the start of an element and closes the element where the `div` ends, so Mermaid gets the source with an extra closing tag at the end. For a two-line diagram with only the `<row>` edge, Mermaid 13.0.0 shows the extra line in its error message:

```text
3 | </row>
```

A tag name must start with an ASCII letter. This is a rule of the [HTML parser](https://html.spec.whatwg.org/multipage/parsing.html#tag-open-state), not something specific to the exporter. For example, `<1개>` stays text because it starts with a digit, while `<meta값유지>` starts with `m` and becomes a tag named `meta값유지`. In the same way, `<meta-value>` is a tag named `meta-value`, not the HTML `meta` element.

## The Solution

If a label contains `<something>`, write `#lt;something#gt;`. The recommended general fix is to stop the browser from seeing literal angle brackets. There are two approaches:

1. **Use Mermaid's entity-code form** — replace `<` with `#lt;` and `>` with `#gt;`, following the [flowchart documentation](https://mermaid.js.org/syntax/flowchart.html#entity-codes-to-escape-characters):

   ```text
   <!-- Before (Error) -->
   rows=<row>
   rows=<unchanged>
   rows=<meta-value>

   <!-- After (Works) -->
   rows=#lt;row#gt;
   rows=#lt;unchanged#gt;
   rows=#lt;meta-value#gt;
   ```

2. **Remove the angle brackets** if they are only notation, for example `rows=row` or `rows=[row]`.

Keep the complete edge label quoted as well: `A -. "200(rows=#lt;row#gt;)" .-> T`. [Quoting](https://mermaid.js.org/syntax/flowchart.html#special-characters-that-break-syntax) lets Mermaid take characters such as parentheses as text, but it does not stop the HTML parser. Entity codes do that. Real tag names such as `<br>` or `<meta>` can also lose text without any error; the [companion post]({% post_url 2025-12-24-vscode-markdown-pdf-tips %}) lists them.

> The extension loads Mermaid from the `markdown-pdf.mermaidServer` setting. The default, `https://unpkg.com/mermaid/dist/mermaid.min.js`, has no version number, so it serves the latest release (13.0.0 on 2026-12-23). To stay on one version, set a URL such as `https://unpkg.com/mermaid@13.0.0/dist/mermaid.min.js`.
{: .prompt-tip }

The pass and fail results here are the same with Mermaid 11.12.2 and 13.0.0. They were checked on an export page rebuilt from the extension's `template.html` and code-block callback and rendered in headless Chrome, with solid and dotted edge labels. The export was not run from inside VS Code.

**Lesson:** Do not rely on character-language tricks. Quote the label and encode literal angle brackets with Mermaid entity codes, or remove the brackets.

## A Wrong First Guess: `AND` / `OR`

I first suspected the words `AND` and `OR` in edge labels, such as `"q=[cond1, AND, cond2]"`. That was wrong: both words render in solid and dotted edge labels with Mermaid 11.12.2 and 13.0.0.

## Quick Reference

| Issue | Trigger | Solution |
|-------|---------|----------|
| Angle brackets | `<row>`, `<meta-value>` | `#lt;row#gt;` or no brackets |
| Version changes | URL without a version | Add one to the URL |

## Conclusion

Mermaid is powerful for documentation, but VS Code's Markdown PDF extension puts the diagram into an HTML page unescaped, so the HTML parser reads your labels first.

**Key Takeaways:**
1. Encode angle brackets as `#lt;` / `#gt;` when they must be displayed literally, or drop them.
2. A `<` followed by an ASCII letter starts a tag, so a made-up name such as `<meta-value>` fails too.
3. Put a version number in `markdown-pdf.mermaidServer` if exports must stay on one Mermaid version.
