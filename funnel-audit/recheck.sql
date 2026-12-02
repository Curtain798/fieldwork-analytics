-- Run against the generated audit.sqlite database. Side labels live in periods.
WITH counts AS (
    SELECT o.segment,
           SUM(CASE WHEN p.side = 'baseline' THEN 1 ELSE 0 END) AS base_rows,
           SUM(CASE WHEN p.side = 'comparison' THEN 1 ELSE 0 END) AS comp_rows,
           SUM(CASE WHEN p.side = 'baseline' THEN o.visitors ELSE 0 END) AS base_visitors,
           SUM(CASE WHEN p.side = 'comparison' THEN o.visitors ELSE 0 END) AS comp_visitors,
           SUM(CASE WHEN p.side = 'baseline' THEN o.conversions ELSE 0 END) AS base_conversions,
           SUM(CASE WHEN p.side = 'comparison' THEN o.conversions ELSE 0 END) AS comp_conversions
    FROM observations AS o
    JOIN periods AS p ON p.label = o.period
    GROUP BY o.segment
), rates AS (
    SELECT *,
           1.0 * base_conversions / NULLIF(base_visitors, 0) AS base_rate,
           1.0 * comp_conversions / NULLIF(comp_visitors, 0) AS comp_rate,
           1.0 * base_visitors / SUM(base_visitors) OVER () AS base_weight,
           1.0 * comp_visitors / SUM(comp_visitors) OVER () AS comp_weight
    FROM counts
), effects AS (
    SELECT *,
           CASE WHEN base_visitors > 0 AND comp_visitors > 0
                THEN 50.0 * (base_weight + comp_weight) * (comp_rate - base_rate)
                ELSE 0.0 END AS within_pp,
           CASE WHEN base_visitors > 0 AND comp_visitors > 0
                THEN 50.0 * (comp_rate + base_rate) * (comp_weight - base_weight)
                ELSE 0.0 END AS mix_pp,
           CASE WHEN base_visitors = 0 AND comp_visitors > 0 THEN 100.0 * comp_weight * comp_rate
                WHEN comp_visitors = 0 AND base_visitors > 0 THEN -100.0 * base_weight * base_rate
                ELSE 0.0 END AS entry_exit_pp
    FROM rates
)
SELECT *, within_pp + mix_pp + entry_exit_pp AS change_pp
FROM effects
ORDER BY segment;
