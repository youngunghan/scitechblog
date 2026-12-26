---
title: "SQL Pattern: Tie-Aware Top Rows per Group"
date: 2026-06-14 00:00:00 +0900
permalink: /posts/sql-tie-aware-top-rows-per-group/
categories: [SQL, Patterns]
tags: [sql, cte, window-function]
description: "A reusable SQL pattern for aggregating entities within groups and returning all ties at the top rank."
image:
  path: assets/img/posts/algo/math.webp
  alt: "Tie-aware top-per-group SQL pattern"
author: seoultech
mermaid: true
---

## Scope

This note documents a reusable **top-per-group** technique.

The abstract task is:

1. discard rows that should not contribute,
2. aggregate a numeric measure for each entity within each group,
3. rank the aggregated entities inside their group,
4. return every entity tied at the highest rank.

The relation, the columns and the rows are generic placeholders; no specific problem, and no schema or data of one, is shown. The query returns `group_key`, `entity_key` and `aggregate_value`, one row per entity within a group, for every entity tied at rank 1 of its group.

> **Update (2026-12).** The query did not handle an entity whose measures are all `NULL`. On PostgreSQL and Oracle, `DESC` puts that `NULL` total first, so the entity could be returned as the winner. The added `HAVING` line removes such entities.
{: .prompt-info }

## Why the Pattern: `MAX()` Alone Is Awkward

`MAX(aggregate_value)` can find the winning value for each group, but it does not retain the entity associated with that value. Joining the maximum back to the aggregate is valid, but a window function usually states the intent more directly and makes tie behavior explicit.

The query has three logical stages:

```mermaid
flowchart LR
    A["Eligible source rows"] --> B["Aggregate by group and entity"]
    B --> C["Rank within each group"]
    C --> D["Keep rank 1, including ties"]
```

## Generic Pattern

Assume a placeholder relation with these conceptual columns:

| Placeholder | Meaning |
|---|---|
| `group_key` | Partition whose winner is selected independently |
| `entity_key` | Candidate being compared within the group |
| `metric_value` | Numeric contribution to aggregate |
| `is_valid` | Whether the row may contribute |

```sql
WITH per_entity AS (
  SELECT
    group_key,
    entity_key,
    SUM(metric_value) AS aggregate_value
  FROM measurements
  WHERE is_valid = TRUE
  GROUP BY
    group_key,
    entity_key
  HAVING SUM(metric_value) IS NOT NULL
),
ranked AS (
  SELECT
    group_key,
    entity_key,
    aggregate_value,
    RANK() OVER (
      PARTITION BY group_key
      ORDER BY aggregate_value DESC
    ) AS group_rank
  FROM per_entity
)
SELECT
  group_key,
  entity_key,
  aggregate_value
FROM ranked
WHERE group_rank = 1
ORDER BY
  group_key,
  entity_key;
```

Replace the relation, columns, filter, and aggregation rule with values from a schema you are permitted to document. On SQL Server, and on Oracle before 23ai, write the filter as `is_valid = 1` or compare with your own flag value.

To try the query on PostgreSQL or SQLite, use this input. It has a tie in `g1`, one invalid row, and three entities (`d`, `x`, `y`) whose only measure is `NULL`:

```sql
CREATE TABLE measurements (
  group_key    TEXT,
  entity_key   TEXT,
  metric_value INTEGER,
  is_valid     BOOLEAN
);

INSERT INTO measurements VALUES
  ('g1', 'a', 6,    TRUE),
  ('g1', 'a', 4,    TRUE),
  ('g1', 'b', 10,   TRUE),
  ('g1', 'b', 50,   FALSE),
  ('g1', 'c', 7,    TRUE),
  ('g1', 'd', NULL, TRUE),
  ('g2', 'e', 3,    TRUE),
  ('g3', 'x', NULL, TRUE),
  ('g3', 'y', NULL, TRUE);
```

The query returns these rows on PostgreSQL 19.0 (`psql` output), and the same three rows on SQLite 3.51.1:

```text
 group_key | entity_key | aggregate_value
-----------+------------+-----------------
 g1        | a          |              10
 g1        | b          |              10
 g2        | e          |               3
(3 rows)
```

`a` and `b` tie at 10, because the invalid row of 50 is filtered out before the sum. `g3` has no row, because none of its entities has a non-`NULL` total. Without the `HAVING` line, PostgreSQL returns `d` with a `NULL` total as the only winner of `g1`.

## Clause-by-Clause

### Why `RANK()`

The choice of window function defines the tie policy:

| Function | Equal top values | Appropriate when |
|---|---|---|
| `RANK()` | Every tied row receives rank 1 | All co-winners must be returned |
| `DENSE_RANK()` | Same top-row result as `RANK()` | Later ranks are also consumed and gaps are unwanted |
| `ROW_NUMBER()` | Exactly one row receives 1 | A deterministic tie-break rule selects one winner |

For a single `WHERE group_rank = 1` filter, `RANK()` and `DENSE_RANK()` return the same top ties. `ROW_NUMBER()` is different: without a complete tie-break order, which tied row wins can be arbitrary.

If the requirement is exactly one row, encode that policy rather than discarding ties accidentally:

```sql
ROW_NUMBER() OVER (
  PARTITION BY group_key
  ORDER BY aggregate_value DESC, entity_key ASC
) AS group_row
```

### Order of Operations

The filter on source rows belongs before aggregation, because excluded rows must not affect the totals. The rank filter belongs in an outer query or [common table expression (CTE)](https://www.postgresql.org/docs/current/queries-with.html), because a window result is not available to the same query block's `WHERE` clause in portable SQL.

The order of operations is therefore:

```text
FROM / WHERE
  -> GROUP BY / aggregate
  -> HAVING
  -> window rank
  -> rank filter
  -> final presentation order
```

## Edge Cases to Decide Explicitly

- **Ties:** return every top tie with `RANK()`, or define a deterministic secondary key with `ROW_NUMBER()`.
- **Null measures:** decide whether `NULL` should be ignored by `SUM`, converted with `COALESCE`, or invalidate the row. If `SUM` ignores it, an entity with only `NULL` values still gets a `NULL` total.
  - *Sort order:* under `DESC`, PostgreSQL and Oracle sort that total first, while MySQL, SQL Server, and SQLite sort it last.
  - *To drop such entities,* keep the `HAVING` line. A group that has no other entity then disappears from the result.
  - *To keep them,* remove that line and write `ORDER BY aggregate_value DESC NULLS LAST`, so that such an entity ranks last. MySQL and SQL Server do not have `NULLS LAST`; their plain `DESC` already puts these totals last. In a group with only such entities, they all tie at rank 1, and the query returns each of them with a `NULL` total.
- **Empty groups:** groups with no eligible rows disappear; generate them from a separate group table if they must remain visible.
- **Numeric types:** use an exact decimal type for money-like values rather than binary floating point.
- **Final ordering:** window ranking does not guarantee output order, so add an explicit final `ORDER BY` when stable presentation matters.

## Key Takeaways

1. Aggregate at the entity-within-group grain before ranking.
2. Make the tie policy a deliberate choice of window function.
3. Filter source rows before aggregation and window results afterward.
