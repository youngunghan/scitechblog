---
title: "VS Code Markdown PDF Extension: Tips and Gotchas"
date: 2025-12-24 14:30:00 +0900
categories: [Development, VS Code]
tags: [vscode, markdown, pdf, mermaid, extension, troubleshooting]
description: "Practical tips for using the Markdown PDF extension in VS Code, including common pitfalls with Mermaid diagrams."
image:
  path: assets/img/posts/troubleshooting/vscode_markdown_pdf_thumbnail.png
  alt: VS Code Markdown PDF Tips
author: seoultech
mermaid: true
---

## Introduction

I spent 2 hours debugging a Mermaid diagram that worked perfectly in VS Code's preview but crashed during PDF export. The error message was just "Syntax error in text" with no line number. After multiple trial-and-error sessions, I compiled this list of gotchas that I wish I knew earlier.

> The Mermaid failures in this post come from the export page itself. Markdown PDF puts the diagram source into a `<div class="mermaid">` element without escaping it, so the browser reads text such as `<row>` as an HTML tag before Mermaid sees it. This is not a Mermaid grammar rule. Mermaid's flowchart docs warn about other things: the lowercase `end` keyword, and node IDs that start with `o` or `x` immediately after a link, as in `A---oB`.
{: .prompt-info }

> **Update (2026-12).** An earlier version of this post blamed `AND`/`OR` in edge labels. That was a wrong first guess: both render in Mermaid 11.12.2 and 13.0.0. It also offered quoting and `&lt;row&gt;` as fixes, but quoting does not help, and `&lt;row&gt;` loses the text in 11.12.2. Use `#lt;row#gt;` or drop the brackets.
{: .prompt-info }

---

## The Two Common Traps

Before diving into details, here are the two causes behind the export failures in this post:

| Trap | Problem | Solution |
|------|---------|----------|
| **Angle Brackets** | `<row>` is read as a tag | `#lt;row#gt;` or no brackets |
| **Real HTML Tags** | `<div>` fails; `<br>`, `<meta>` can lose text | `#lt;div#gt;` or rename |

The results below were checked by rebuilding the export page the way the extension does (its `template.html` and code-block callback, taken from the source of 2.2.0 and of 1.5.0, the release when this post was written) and rendering it in headless Chrome, in node and edge labels, with solid and dotted arrows. The export was not run from inside VS Code.

The extension loads Mermaid from the `markdown-pdf.mermaidServer` setting. The default, `https://unpkg.com/mermaid/dist/mermaid.min.js`, has no version number, so it serves the latest release (13.0.0 on 2026-12-23). To stay on one version, set a URL such as `https://unpkg.com/mermaid@13.0.0/dist/mermaid.min.js`.

Extension releases 2.0.0 (April 2026), 2.1.0 (May 2026), and 2.2.0 (July 2026) still insert the diagram unescaped. 2.1.0 started sanitizing raw HTML in the Markdown body, but a Mermaid code block does not pass through that step. 2.2.0 added a `Markdown PDF` output channel and the `Markdown PDF: Output Diagnostics` command, useful when you report an export problem.

---

## Trap #1: Angle Brackets = HTML?

The PDF exporter uses Puppeteer (headless Chrome). Before Chrome renders anything, the extension builds an HTML page, and your diagram source goes into it [as it is](https://github.com/yzane/vscode-markdown-pdf/blob/2.2.0/src/utils.ts#L429-L434):

```html
<div class="mermaid">flowchart LR
  A -.->|"200(rows=<row>)"| T
</div>
```

The browser parses this page first. It reads `<row>` as the start of an unknown element and closes that element where the `div` ends. Mermaid then reads the `div` contents back as HTML, gets a stray `</row>` as an extra last line, and reports a syntax error.

### Which Brackets Fail?

A `<` followed by an ASCII letter starts a tag.

| In a label | Mermaid 11.12.2 | Mermaid 13.0.0 | Why |
|------------|-----------------|----------------|-----|
| `<row>` | Syntax error | Syntax error | A letter: tag |
| `<unchanged>` | Syntax error | Syntax error | A letter: tag |
| `<row해당>` | Syntax error | Syntax error | Letter first: tag |
| `<1개>` | Shown as written | Shown as written | A digit: text |
| `<해당row>` | Shown as written | Shown as written | Korean first: text |

### Fix: Use Entity Codes or Drop the Brackets

Mermaid has its own [entity codes](https://mermaid.js.org/syntax/flowchart.html#entity-codes-to-escape-characters): `#lt;` for `<` and `#gt;` for `>`. The browser sees no tag, and Mermaid turns the codes back into brackets. Quoting and HTML entities look like fixes too, but they are not reliable:

| In the source | Mermaid 11.12.2 | Mermaid 13.0.0 |
|---------------|-----------------|----------------|
| `"200(rows=<row>)"` | Syntax error | Syntax error |
| `"200(rows=&lt;row&gt;)"` | Lost: `200(rows=)` | `200(rows=<row>)` |
| `"200(rows=#lt;row#gt;)"` | `200(rows=<row>)` | `200(rows=<row>)` |
| `"200(rows=row)"` | `200(rows=row)` | `200(rows=row)` |

The quotes are Mermaid syntax, and the HTML parser runs before Mermaid, so they cannot protect the brackets.

```markdown
Before (syntax error, even though the label is quoted):
A -.->|"200(rows=<row>)"| T

After (works in both versions):
A -.->|"200(rows=#lt;row#gt;)"| T
```

As a secondary quick hack, a Korean character right after `<` also keeps the text from being read as a tag:

```markdown
A -.->|"200(rows=<해당row>)"| T
```

---

## Trap #2: Real HTML Tag Names

A placeholder that happens to be a real HTML tag name is read as that tag, and what you see depends on the tag. A made-up name such as `<meta-value>` is a tag to the parser too:

| In a label | Mermaid 11.12.2 | Mermaid 13.0.0 | Alternative |
|------------|-----------------|----------------|-------------|
| `<div>` | Syntax error | Syntax error | `#lt;div#gt;`, `DIV` |
| `<span>` | Syntax error | Syntax error | `#lt;span#gt;`, `SPAN` |
| `<meta-value>` | Syntax error | Syntax error | `#lt;meta-value#gt;` |
| `<br>` | Line break | Line break | `#lt;br#gt;`, or use `/` |
| `<meta>` | Text lost | Shown as written | `#lt;meta#gt;`, `META` |

A syntax error at least tells you something is wrong. `<br>` and `<meta>` do not, so read the labels in the exported PDF.

For how this diagnosis was narrowed down, see the companion post [Troubleshooting Mermaid Diagram Syntax in Markdown PDF Export]({% post_url 2025-12-24-troubleshooting-mermaid-diagram-syntax %}).

---

## Quick Fix Checklist

Before exporting to PDF, search for these patterns:

```mermaid
flowchart TD
    Q1{Export Failed?}
    Q1 -->|Yes| C1["Find labels like #lt;row#gt; or #lt;div#gt;"]
    C1 --> F1["Use entity codes or drop the brackets"]

    F1 --> Q2{Still Failing?}
    Q2 -->|Yes| A1["Export incrementally to find the problematic section"]
    Q2 -->|No| A2["Success!"]
```

---

## Configuration Tips

### Fix Korean Text Rendering

If Korean appears as boxes, use a **local** stylesheet plus a system-installed Korean font. A remote Google Fonts URL is unreliable for PDF export — the extension's docs note online CSS works for JPG/PNG but has problems with PDF, and `markdown-pdf.styles` expects local paths:

```json
{
  "markdown-pdf.styles": ["./korean.css"]
}
```

```css
/* korean.css */
body { font-family: 'Noto Sans KR', sans-serif; }
```

Install the **Noto Sans KR** font on the machine that runs the export, because the browser looks up a plain `font-family` name among the installed fonts. A bare `css2` Google Fonts URL only ships `@font-face` rules with no `body` `font-family`, so it wouldn't change the render font even if it loaded.

### Page Layout Settings

```json
{
  "markdown-pdf.format": "A4",
  "markdown-pdf.margin.top": "20mm",
  "markdown-pdf.margin.bottom": "20mm",
  "markdown-pdf.margin.left": "15mm",
  "markdown-pdf.margin.right": "15mm"
}
```

---

## Workflow: Avoiding Export Pain

```mermaid
flowchart LR
    W[Write section] --> P[Preview in VS Code]
    P --> E[Export to PDF]
    E --> Q{Success?}
    Q -->|Yes| W
    Q -->|No| D[Debug with checklist]
    D --> W
```

**Key**: Export after every few sections, not at the end. Finding the problematic line in a 200-line document is painful.

---

## Summary

| Problem | Quick Fix |
|---------|-----------|
| `<english>` fails | `#lt;english#gt;` or no brackets (hack: `<한글>`) |
| `<br>`, `<meta>` can lose text | `#lt;br#gt;`, `#lt;meta#gt;`, `META` |
| Korean is broken | Add Noto Sans KR font |
| Export is slow | Split into smaller files |

The extension is powerful once you know the workarounds. Most of my issues came from Mermaid diagrams, so check those first.
