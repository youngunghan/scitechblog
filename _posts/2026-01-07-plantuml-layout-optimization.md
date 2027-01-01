---
title: "[Troubleshooting] PlantUML Diagram Layout Optimization: From Grid to Vertical Stack"
description: "Optimizing PlantUML diagram layout: from a grid with detouring arrows to a narrow vertical stack."
date: 2026-01-07 14:00:00 +0900
categories: [Development, Troubleshooting]
tags: [plantuml, documentation, troubleshooting, diagram]
author: seoultech
image:
  path: assets/img/posts/plantuml-layout-optimization/blog_fig_03_vertical_success.webp
  alt: Vertical Stack Layout Success
---

## Introduction

When documenting API test scenarios, the primary goal is to **visualize complex interactions at a glance**. While Mermaid.js is effective for simple diagrams, it often struggles with sophisticated scenarios. This post details the **layout optimization process (Grid → Star → Vertical)** undertaken while migrating to PlantUML to resolve rendering issues. The symptoms were message text that overlapped, diagrams that came out very wide, and an arrow that ran through its own label.

> **Environment:** this post gives no versions for the original incidents. Its tests used Mermaid 11.12.2 and PlantUML 1.2026.10, the layouts of Problem 3 with the built-in [Smetana](https://plantuml.com/layout-engines) engine. The four PlantUML diagrams of the listings were drawn on Linux with OpenJDK 21.
{: .prompt-info }

> **Update (2026-12).** This post claimed that a grid layout forces arrows to cross. In my test no arrows crossed; one took a detour around a box and cut through its own label. The two diagram listings did not compile, and the `-[hidden]down-` link in the second one widens a left-to-right diagram into a staircase. Mermaid can also wrap long sequence messages, which the post had left out.
{: .prompt-info }

## Problem 1: Text Overlap in Mermaid

### Symptom

When using Mermaid's sequence diagram, long API request/response messages caused text to overlap or arrows to pierce through the text, making it unreadable.

- **Expected:** a readable sequence diagram.
- **Actual:** text that overlapped or arrows that pierced through it, as described above.
- **Reproduction:** I could not reproduce the overlap on Mermaid 11.12.2: one long JSON message gave only a very wide diagram.
- **Environment:** see the Environment note in the Introduction.

### Root Cause

By default, Mermaid does not wrap message text in a sequence diagram, so one long request stretches the whole diagram. It does have a wrapping option: set [`sequence: { wrap: true }`](https://github.com/mermaid-js/mermaid/blob/mermaid%4011.12.2/packages/mermaid/src/docs/config/directives.md) in the Mermaid configuration, or start a single message with `wrap:` (`Tester->>API: wrap: POST /items ...`). I could not reproduce the overlap on Mermaid 11.12.2: in a test with one long JSON message the diagram was only very wide, and either option cut the width of its `viewBox` to about a third (1263 to 450 in my browser; the exact numbers depend on fonts).

### Solution

I migrated to **PlantUML**, which offers granular control over rendering styles. Instead of relying on a Markdown plugin, I adopted a workflow of rendering to PNG externally and embedding it into the document, ensuring consistent results. If long messages are your only problem, wrapping them in Mermaid may be enough.

**Lesson:** Try the renderer's own options first (for long sequence messages, Mermaid's `wrap`). Switching tools, here to PlantUML rendered to PNG, is worth it when you need control that your current tool does not give you.

## Problem 2: Extreme Diagram Width

### Symptom

Immediately after switching to PlantUML, the diagrams rendered abnormally wide. Long API calls containing JSON parameters printed on a single line, resulting in extremely wide images that looked tiny when embedded in the document.

### Root Cause

By default, PlantUML does not wrap message text. In a document environment with limited width, "wide images" are fatal to readability.

### Solution

I applied the [`skinparam maxMessageSize` option](https://plantuml.com/sequence-diagram#8659eac9bf4c2629) to force text wrapping.

```plantuml
@startuml
' Before
Tester -> API : POST /items {"name": "example item", "description": "a long JSON body that keeps going on one line", "tags": ["a", "b", "c"]}
API --> Tester : 201 Created
@enduml

@startuml
' After
' Without the next line, the whole message is drawn on one line
skinparam maxMessageSize 150
Tester -> API : POST /items {"name": "example item", "description": "a long JSON body that keeps going on one line", "tags": ["a", "b", "c"]}
API --> Tester : 201 Created
@enduml
```

This single setting properly wrapped the text, significantly improving the aspect ratio of the diagram. With PlantUML 1.2026.10, this example goes from 908 px wide without the line to 235 px with it.

**Lesson:** PlantUML does not wrap message text by default — set `skinparam maxMessageSize` so long messages don't blow the diagram up horizontally.

## Problem 3: Detours and Struck-Through Labels in a Grid Layout

### Symptom

In scenarios where a Tester sequentially calls multiple APIs, I attempted a **grid** layout for spatial efficiency. In my test, a 2x2 grid (the Tester and three APIs) drew cleanly: all arrows start at the Tester, and none crossed another. The trouble started with more components. This is a 2x3 grid with five APIs:

```plantuml
@startuml
' Before
!pragma layout smetana

actor Tester as tester
rectangle "Login API" as login
rectangle "Search API" as search
rectangle "Create API" as create
rectangle "Update API" as update
rectangle "Delete API" as delete

' Hidden links force the grid:
' Tester, Login, Search on top; Create, Update, Delete below
tester -[hidden]right- login
login -[hidden]right- search
create -[hidden]right- update
update -[hidden]right- delete
tester -[hidden]down- create
login -[hidden]down- update
search -[hidden]down- delete

tester -right-> login : POST /login
tester -right-> search : GET /items
tester --> create : POST /items
tester --> update : PUT /items/7
tester --> delete : DELETE /items/7
@enduml
```

![Figure 1: Grid layout, where one arrow bends around a box and cuts through its own label](/assets/img/posts/plantuml-layout-optimization/blog_fig_01_grid_fail.webp){: width="490" height="227" }
_Figure 1: the 2x3 grid, drawn by PlantUML 1.2026.10 with its built-in Smetana layout engine._

Search API sits behind Login API as seen from the Tester. The arrow to it has to **bend around Login API**, and its line **runs through its own `GET /items` label**.

### Root Cause

A single orchestrator calling several components is a **star topology**. A **grid** puts some components behind others as seen from the caller. An arrow to such a component may need a detour, and a detour can cut through a label.

### Solution: Iterative Optimization

Two structural approaches were evaluated to resolve this.

**Iteration 1: Horizontal Star (Failed)**
- Placed the Tester at the top and APIs in a row at the bottom (the code above without the `[hidden]` links and with plain `-->` arrows).
- **Result**: No more detours, but every API makes the diagram wider: 589 px with five APIs and 905 px with eight (recurrence of Problem 2).

![Figure 2: Star layout, one row of five APIs under the Tester](/assets/img/posts/plantuml-layout-optimization/blog_fig_02_wide_fail.webp){: width="589" height="194" }
_Figure 2: the same five APIs as a horizontal star, 589 px wide._

**Iteration 2: Vertical Stack (Success)**
- I flipped the layout **90 degrees**.
- [**Left to Right Direction**](https://plantuml.com/component-diagram#9a49d5ae2dd333a4): Changed the flow from left to right.
- **Vertical Stack**: Stacked APIs **vertically** on the right.

No hidden links are needed for the stack: in my test the APIs stacked in the order they were declared. Adding `-[hidden]down-` links between them, as this post used to recommend, pushes each API further to the right and produces a wide staircase.

This is the source of Figure 3, without the margin block used for the cover:

```plantuml
@startuml
' After
' Use the built-in Smetana layout engine (no Graphviz install needed)
!pragma layout smetana

' 1. Change the flow to left -> right
left to right direction

actor Tester as tester
rectangle "Login API" as login
rectangle "Search API" as search
rectangle "Create API" as create
rectangle "Update API" as update
rectangle "Delete API" as delete

' 2. No hidden links: the boxes stack on their own

' 3. One arrow per API
tester --> login : POST /login
tester --> search : GET /items
tester --> create : POST /items
tester --> update : PUT /items/7
tester --> delete : DELETE /items/7
@enduml
```

![Figure 3: Vertical stack layout, five APIs stacked to the right of the Tester](/assets/img/posts/plantuml-layout-optimization/blog_fig_03_vertical_success.webp){: width="542" height="284" }
_Figure 3: the same five APIs as a vertical stack, 309 px wide without the side margins._

Widths in px, measured with PlantUML 1.2026.10 and the Smetana engine, with a short label on every arrow. Graphviz or other fonts can give different numbers.

| Layout | 2 APIs | 3 APIs | 5 APIs | 8 APIs |
|--------|-------:|-------:|-------:|-------:|
| Horizontal star | 222 | 336 | 589 | 905 |
| Left to right, with `-[hidden]down-` | 396 | 607 | 981 | 1452 |
| Left to right, no hidden links | 274 | 278 | 309 | 309 |

**Lesson:** For a 1:N (orchestrator) interaction, a grid can cost detours and a single row costs width. Use `left to right direction` without hidden links, and the components stack downward.

## Quick Reference

| Component | Optimization Strategy |
|-----------|-----------------------|
| **Text Rendering** | Apply `skinparam maxMessageSize` to force text wrapping and prevent excessive width. |
| **Topology** | Avoid **Grid Layouts** for 1:N (Orchestrator) relationships: arrows can detour around boxes and cut through labels. |
| **Layout Direction** | Use **Vertical Stack** (`left to right direction`, no `hidden` links) for a scalable, readable structure. |

## Conclusion

The **"Vertical Stack Layout"** worked best of the three layouts I tried.

**Key Takeaways:**

1.  **Readability**: The diagram stays narrow, so a document column does not have to shrink it.
2.  **Integrity**: The arrows fan out from the Tester without crossing each other or running through a label (checked with 2, 3, 5 and 8 APIs).
3.  **Scalability**: The diagram grows in height with added APIs, while its width stays between 274 and 309 px from two to eight APIs.

Optimizing diagram layouts requires matching the topology to the information structure, rather than simply switching tools.
