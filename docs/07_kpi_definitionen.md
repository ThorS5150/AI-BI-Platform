# 07 KPI Definitions

Status: 2026-12-03. This catalog is the only set of KPIs the agent's `kpi_tool` may use. Free-form SQL goes through `sql_tool` (read-only).

Source: `gold_fact_sales`, joined to `gold_dim_date`, `gold_dim_dealer`, `gold_dim_location` and `gold_dim_model` where needed. Column names as in docs/05.

| KPI | Definition | Columns | Unit | Owner |
|---|---|---|---|---|
| Revenue | SUM(revenue) | revenue | CAD | Project author |
| Units sold | SUM(units_sold) | units_sold | units | Project author |
| Average revenue per unit | Revenue / Units sold | revenue, units_sold | CAD per unit | Project author |
| Revenue, prior year | Revenue of the year before the selected year | revenue, dim_date.year | CAD | Project author |
| Revenue growth YoY | Revenue (selected year) / Revenue (prior year) - 1 | revenue, dim_date.year | % | Project author |
| Average discount per unit | SUM(discount × units_sold) / SUM(units_sold) | discount, units_sold | CAD per unit | Project author |
| Test drives | SUM(test_drives_booked). Test drives are counted as booked, the source has no completed count. | test_drives_booked | count | Project author |
| Lead-to-test-drive rate | SUM(test_drives_booked) / SUM(online_leads) | online_leads, test_drives_booked | % | Project author |
| Days of inventory | Average inventory_available / average units sold per day | inventory_available, units_sold, dim_date | days | Project author |
| Share of zero-sales rows | Rows with units_sold = 0 / all rows | units_sold | % | Project author |

## Rules
- Ratios are computed from sums, never as the average of row-level ratios.
- Date filters use `dim_date`. Years are calendar years.
- Division by zero returns NULL, not 0.
- The `kpi_tool` accepts only these KPIs and the dimensions and date filters they support.

## Units of the base columns
- `discount` is an amount in CAD per unit. The weighted average above therefore uses `discount × units_sold`.
- `final_price` is the price per unit. `revenue` is defined as `final_price × units_sold`. Summing `final_price` without weighting by `units_sold` does not give a money amount.

## Not defined (refused by the agent)
- **Gross take per vehicle (Bruttoertrag)**: not in the catalog. A draft used `SUM(final_price) / SUM(units_sold)`, which ignores `units_sold` in the sum and is not a money amount per car. Decision 2026-12-03: the agent answers `CANNOT_ANSWER`.
- **Earnings (Ertrag)**: removed from the catalog. The data has only revenue, no other income such as interest. Earnings questions are refused as undefined metrics.

## Team definitions for the SQL prompt (2026-12-03)
- **Revenue (Umsatz)** = SUM(revenue).
- **Deals closed (Abschlüsse)** = SUM(units_sold).
- **Sales in units (ventes)** = SUM(units_sold).

## Checks
Run on the Silver rows (407,712):
- Revenue check `revenue == final_price × units_sold`: 0 failures.
- Price check `final_price == base_price - discount`: 0 failures.

## Change log
- 2026-11-19: Catalog defined (9 KPIs). Column names corrected: the earlier draft used `revenue_cad`, `units` and `fact_sales`, which do not exist in the Gold layer.
- 2026-11-19: `discount` confirmed as CAD amount per unit. Discount KPI changed to a unit-weighted average.
- 2026-11-19: Revenue and price checks run on all 407,712 Silver rows, 0 failures each.
- 2026-12-03: Test drive defined as SUM(test_drives_booked). 2024: 378,980 test drives, 859,268 online leads, rate 0.441. Both values agree across the run 7b statements for IDs 6 and 29.
- 2026-12-03: Team decisions for "deals closed" and "ventes" recorded (units).
- 2026-12-03: Gross take set to CANNOT_ANSWER. Earnings removed: the data has only revenue, no other income. The draft formulas are removed from the SQL prompt. Test updated.