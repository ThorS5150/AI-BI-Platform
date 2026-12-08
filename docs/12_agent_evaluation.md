# 11 Agent Evaluation

## Test sets
- `data/eval/agent_testset.csv` (set 1): 30 questions (26 English, 4 French). Written before run 1 by the same author as the router. Used for tuning since run 3.
- `data/eval/agent_testset_independent.csv` (set 2): 30 questions (24 English, 6 French). Written after run 1. Used for tuning since run 3.
- `data/eval/agent_testset_holdout.csv` (set 3): 30 questions (24 English, 6 French). Written before run 3. Its baseline misses were seen before the keyword change, so it is not a clean test.
- `data/eval/agent_testset_set4.csv` (set 4): 30 questions (24 English, 6 French). Written after the router v2 change, without changing the router afterwards. This is the cleanest set so far, but the same author wrote it and knows the keyword lists. It contains 13 KPI questions, of which 10 are pure KPI questions and 3 are mixed (KPI and policy).
- `data/eval/entity_testset.csv` (entity set): 3 questions on lists and counts of models and brands (Montreal 2023). Written 2026-12-04 after the entity routing change. Expected tool: `sql`. Not used for the routing accuracy.
- `data/eval/city_testset_large.csv` (city set, large): 102 questions, 17 cities × 2023, 2024, 2025, for units sold and for average revenue per car. Expected values from `data/eval/city_reference_query.sql`. Written 2026-12-07.
- `data/eval/city_testset_large.csv` (city set, large): 204 questions, 17 cities × 2023, 2024, 2025, for units sold, average revenue per car, average discount per unit and lead to test drive rate. Expected values from `data/eval/city_reference_query.sql`. Written 2026-12-07.

Each row has the question and the expected tool set. Several tools are separated by `;`.

## Metrics
- **Routing accuracy:** share of questions where the predicted tool set equals the expected set exactly.
- **Precision and recall per tool:** kpi, forecast, rag.
- **SQL error rate:** share of generated SQL candidates that fail the guard or Spark. "Ok" means Spark accepted the statement. It does not mean the result is correct. Refusals (`CANNOT_ANSWER`) are not errors and are left out of the denominator.
- **Value error rate:** share of statements whose result is wrong, unsupported or contradicts another statement. Checked by hand against the question, the catalog and the other results. A refusal (`CANNOT_ANSWER`) for an undefined metric counts as correct.

## Target
From docs/01: the agent selects the correct tool in at least 80 % of test questions.

## Scripts and notebook
- `scripts/eval_agent.py [testset.csv] [results.csv]`: routing evaluation. Needs no Databricks, no model and no langgraph.
- `scripts/gen_sql_candidates.py [testset.csv] [candidates.csv]`: generates SQL for the KPI and entity questions with the LLM set by `LLM_PROVIDER` in `.env` (or in the shell). Writes `data/eval/sql_candidates.csv` by default, which is overwritten on every run.
- `scripts/eval_city.py [testset.csv]`: runs the city questions through the KPI tool (fixed templates, no LLM) and compares with `expected_value`.
- `notebooks/04_sql_eval.md`: executes the candidates in Databricks and counts guard and Spark errors.

## Router versions
- **v1 (runs 1 and 2):** keyword lists with generic KPI words ("units", "sales", "revenue") and forecast words ("forecast", "demand", "next N weeks").
- **v2 (runs 3 and 4):** adds specific KPI words ("turnover", "per car", "stock"), French words ("vendu", "prévision", "prévoir", "demande", "ventes"), forecast words ("expect", "project", "outlook"). Generic KPI words count only if the question has no forecast word. The KPI adapter in `modules/agents/adapters.py` got matching patterns.

## Routing results
| Run | Router | Test set | Routing accuracy | Status of the set | Note |
|---|---|---|---|---|---|
| 1 | v1 | set 1 | 27/30 (90 %) | untuned | Optimistic, same author as router |
| 2 | v1 | set 2 | 20/30 (67 %) | untuned | Target 80 % not reached |
| 3a | v1 | set 3 (holdout) | 19/30 (63 %) | baseline | Measured before the change |
| 3b | v2 | set 1 | 30/30 (100 %) | tuned | Not independent any more |
| 3c | v2 | set 2 | 30/30 (100 %) | tuned | Not independent any more |
| 3d | v2 | set 3 (holdout) | 29/30 (97 %) | not clean | See Limits |
| 4 | v2 | set 4 | 23/30 (77 %) | cleanest so far | Target 80 % not reached, no router change after writing the set |

Per tool, run 4 (set 4): kpi precision 0.75, recall 0.69; forecast precision 1.00, recall 0.67; rag precision 0.76, recall 1.00.

Decision (2026-11-21): the keyword router stays as it is (v2). No further keyword changes until a new test set exists.

## SQL error rate
| Run | Test set | Model | Candidates | Guard failures | Spark errors | SQL error rate |
|---|---|---|---|---|---|---|
| 5 | set 4, KPI questions | local model from `.env` | 13 | 0 | 3 | 23 % (3/13) |
| 6 | set 4, KPI questions | local model from `.env` | 13 | 0 | 0 | 0 % (0/13) |
| 7b | set 4, KPI questions, with team definitions in the prompt | Ollama `qwen2.5:7b-instruct` | 13 | 0 | 5 | 42 % (5/12 executed) |
| 7b | set 4, KPI questions, with team definitions in the prompt | Claude Haiku 5.5 | 13 | 0 | 0 | 0 % (0/12 executed) |
| 7c | set 4, KPI questions, earnings removed, gross take refused | Claude Haiku 5.5 | 13 | 0 | 0 | 0 % (0/10 executed) |
| 7d | same as 7c | Ollama `qwen2.5:7b-instruct` | 13 | 0 | 1 | 10 % (1/10 executed) |
| 8 | same as 7c, plus shape rules (no window functions, no nested aggregates) | Ollama `qwen2.5:7b-instruct` | 13 | 0 | 0 | 0 % (0/10 executed) |

Run 7b: ID 23 is a refusal for both models, so it is not counted as an error. The notebook shows it as `guard_error` ("No SELECT statement"), and it is reclassified by hand.

Run 7c and 7d: IDs 1, 3 and 23 are refusals. The notebook shows them as `PARSE_EMPTY_STATEMENT`, which is also a refusal and is reclassified by hand.

Breakdown of run 5:
- Pure KPI questions (10): all 10 ran in Spark. Spark accepted them, values not checked.
- Mixed questions (3, KPI plus policy): all 3 failed.
  - Id 20 "revenue of 2024 and the delivery policy": invented GROUP BY with an aggregate (`GROUP_BY_AGGREGATE`).
  - Id 21 "units sold in 2022 and the warranty cover": invented column `d.warranty_cover` (`UNRESOLVED_COLUMN`).
  - Id 23 "margin per car in 2023 and the financing rules": `f.model` used, but `model` lives in `gold_dim_model`. The join is missing (`UNRESOLVED_COLUMN`). "Margin" is not in the KPI catalog.

Cause: the generator receives the whole question, including the policy part. The question about policy confuses the SQL prompt.

Breakdown of run 7b, Ollama (5 Spark errors):
- ID 1 (earnings): window function inside an aggregate (`windowFunctionInsideAggregateFunctionNotAllowedError`).
- ID 5 (share of days without sales): nested aggregate (`NESTED_AGGREGATE_FUNCTION`).
- ID 6 (test drives): statement cut off after `dl`, so the column is unresolved (`UNRESOLVED_COLUMN`). Probably the 300-token limit (`num_predict`).
- ID 20 (revenue 2024): `lag` without `ORDER BY` (`WINDOW_FUNCTION_FRAME_NOT_ORDERED`).
- ID 25 (ventes 2022): window function inside an aggregate, plus a `UNION ALL` that mislabels the 2021 values as `sales_2022`.

Cause: the prompt with the team definitions did not reduce the error rate for Ollama in run 7b. In run 7 (before the definitions) Ollama had 2 errors of 12. The window-function and nested-aggregate errors appear in the generated statements, not only in the policy questions. The 7B model does not follow the rule "ratios are computed from sums" reliably. Run 7d (below) had fewer errors with the same prompt family, so the error count varies between runs.

## Run 7 (2026-11-30): two LLMs, same test set, same guard path
- Test set: set 4, 13 KPI questions. Generator: `scripts/gen_sql_candidates.py`, with one retry if the guard rejects a statement (in the agent too, `generate_checked_sql()`).
- Ollama: `qwen2.5:7b-instruct` (`LLM_MODEL` in `.env`), `num_predict` 300.
- Claude: `claude-haiku-5-5` via the Anthropic API, `max_tokens` 1024. No temperature, the API rejects it for this model.
- Refusals (`CANNOT_ANSWER`) are counted separately from errors. The notebook shows them as guard or parse errors, so they are reclassified by hand.

| Metric | Ollama 7B | Claude Haiku |
|---|---|---|
| Candidates | 13 | 13 |
| Refusals | 1 (id 23) | 4 (ids 1, 2, 3, 23) |
| Guard errors | 1 (id 7, no table after FROM) | 0 |
| Spark errors | 1 (id 6, UNION ALL syntax) | 0 |
| SQL error rate (of executed) | 2 of 12 = 17 % | 0 of 9 = 0 % |
| Consistent values | 3 (20, 21, 26), 1 partly (2, main value ok, NULL columns) | 5 (5, 6, 20, 21, 26) |
| Plausible, not verified | 0 | 3 (4, 7, 25) |
| Wrong | 4 (4 sum of stock, 5 row share instead of day share, 25 units instead of revenue, 29 conversion 21.4) | 1 (29 conversion 0.249 = units / leads) |
| Definition open | 2 (1 earnings, 3 gross take) | 0 |

- Value error rate: Ollama 4 of 10 (40 %), Claude 1 of 9 (11 %).
- ID 5 (share of days without sales 2021): hand check in Databricks (2026-12-01): 365 days in 2021, all 365 with sales, 0 days without sales. Claude's 0 is right, Ollama's 0.150 is wrong. Ollama counted rows with units 0 instead of days.
- Same question, different answers: ID 26 Ollama's extra column `total_units_sold_2023` = 297,541 contradicts its own 162,430 in the same row.
- Claude's refusals depend on the definition decision for "earnings", "deals closed" and "gross take". Refusing is correct as long as these are not in the catalog.
- Limit: one run per model, 13 questions, values checked by one person. Not independent.

## Run 7b (2026-12-03): after team definitions in the prompt
- Changes since run 7: team definitions in `SYSTEM_PROMPT` (2026-12-01): earnings (Ertrag) = `SUM(final_price)`, gross take per vehicle = `SUM(final_price) / SUM(units_sold)`, deals closed (Abschlüsse) = `SUM(units_sold)`, ventes = units. The KPI pattern for "ventes" maps to `units_sold`, not `revenue`.
- Test set and generator as in run 7. Ollama was run first, then Anthropic, each with its own `sql_candidates.csv`.

| Metric | Ollama 7B | Claude Haiku |
|---|---|---|
| Candidates | 13 | 13 |
| Refusals | 1 (id 23) | 1 (id 23) |
| Spark errors | 5 (ids 1, 5, 6, 20, 25) | 0 |
| SQL error rate (of executed) | 5 of 12 = 42 % | 0 of 12 = 0 % |
| Values checked | not checked (no result values received) | 12 |
| Consistent with definitions | not checked | 1, 2, 5, 6, 20, 21, 25, 26, 29 |
| Plausible, not independently verified | not checked | 3 (gross take 37,155.95), 4 (average stock per month), 7 (2025 vs 2024: 157,149 vs 213,992) |
| Wrong | not checked | 0 |

- Claude, values as seen in Databricks (2026-12-03): ID 1 earnings 2024 = 5,365,471,600; ID 2 deals closed 2023 = 162,430; ID 3 gross take 2022 = 37,155.951033; ID 25 ventes 2022 = 135,111 (same as Ollama's ID 21 units 2022, so two statements agree); ID 29 conversion 2024 = 0.44105 = 378,980 / 859,268.
- ID 6 was "contradictory" in run 6 (471,304 test drives in 2024 against 378,980 in ID 29). In run 7b both statements give 378,980 test drives for 2024, so the contradiction is resolved, and the definition is `test_drives_booked`.
- ID 5: Claude's 0.0 matches the hand check from run 7.
- ID 20: revenue 2024 = 12,824,535,800, matches the catalog value.
- Limit: one run per model, 13 questions, values checked by one person. The Ollama values were not checked, so the comparison of values is one-sided.
- Decision after this run (2026-12-03): earnings (ID 1) is removed, the data has only revenue and no other income. Gross take per vehicle (ID 3) is refused as undefined. Both are now `CANNOT_ANSWER`. The Claude values for IDs 1 and 3 above were measured before this decision and do not count any more.

## Run 7c (2026-12-03): after the decision, Claude Haiku only
- Changes since run 7b: earnings removed from the prompt and the catalog (the data has only revenue, no other income). Gross take per vehicle refused (`CANNOT_ANSWER`). The general refusal rule now names earnings.
- Only Claude was re-run in this step.
- Guard: 10 of 13 passed. IDs 1, 3 and 23 returned no SELECT, so they are refusals.
- Spark: all 10 executable statements ran without error.

| Metric | Claude Haiku 5.5 (7c) |
|---|---|
| Candidates | 13 |
| Refusals | 3 (ids 1, 3, 23) |
| Spark errors | 0 |
| SQL error rate (of executed) | 0 of 10 = 0 % |

Values as seen in Databricks (2026-12-03):
- ID 2 deals closed 2023 = 162,430. Correct.
- ID 4 inventory 2025, monthly sums of `inventory_available` (Jan 46,589 to Dec 53,624), total 587,951. The definition changed from run 7b (average stock per month). Plausible, not independently verified.
- ID 5 share of days without sales 2021 = 0.0. Correct, matches the hand check from run 7.
- ID 6 online leads 859,268, test drives 378,980, rate 0.44105. Correct.
- ID 7 units 2025 = 157,149, units 2024 = 213,992, difference −56,843. Correct arithmetic, year choice plausible.
- ID 20 revenue 2024 = 12,824,535,800. Correct.
- ID 21 units 2022 = 135,111. Correct, matches ID 25.
- ID 25 ventes 2022 = 135,111. Correct.
- ID 26 units 2023 = 162,430. Correct.
- ID 29 conversion 2024 = 0.44105. Correct.

- Limit: one run, 10 values, checked by one person. The refusals for 1 and 3 are correct by the new decision, not by a value check.

## Run 7d (2026-12-04): Ollama with the same prompt as run 7c
- Same prompt and test set as run 7c. Only Ollama was run. Its statements differ from run 7b, so the two Ollama runs are not comparable statement by statement.
- Guard: 10 of 13 passed. Refusals: IDs 1, 3, 23 (`PARSE_EMPTY_STATEMENT`, correct by the new decision).
- Spark: 9 statements ran, 1 error (ID 5, `NESTED_AGGREGATE_FUNCTION`).

| Metric | Ollama 7B (7d) |
|---|---|
| Candidates | 13 |
| Refusals | 3 (ids 1, 3, 23), all correct |
| Spark errors | 1 (id 5) |
| SQL error rate (of executed) | 1 of 10 = 10 % |
| Values correct | 2, 4, 6, 29 |
| Partly correct | 25 (value right, extra row with a mislabeled 2021 value), 26 (2023 right, 2022 column 0) |
| Wrong | 7 (compares 2021 with 2020, not the last year), 20 (difference equals the full revenue), 21 (2022 units 349,029 instead of 135,111) |

- ID 4 (inventory 2025 = 587,951) equals the sum of the monthly values from Claude in run 7c.
- Claude in run 7c had no wrong values. Ollama has 3 wrong and 2 partly wrong values out of 10 executed.
- Variance: run 7b had 5 Spark errors, run 7d has 1, with the same test set. The prompt change between them only removed earnings (ID 1) and the gross take rule. The difference is more likely run-to-run variance of the model than the prompt. One run per model, so this cannot be decided yet.
- Limit: one run, values checked by one person.

## Run 8 (2026-12-05): Ollama, shape rules added
- Change since run 7d: `check_generated()` in `modules/agents/sql_gen.py` runs the guard and then rejects window functions (`OVER`, `LAG`, `LEAD`, `RANK`, `ROW_NUMBER`, `DENSE_RANK`) and nested aggregates (for example `SUM(COUNT(...))`) before Spark. A rejection triggers the one retry with the reason, as before. The generator and the agent use the same check.
- Prompt, test set and model as in run 7d.
- Guard: 10 of 13 passed. Refusals: IDs 1, 3, 23 (`No SELECT statement`). No statement was rejected by the new shape rules. ID 5 came out without a nested aggregate this time.
- Spark: 10 statements ran, 0 errors.

| Metric | Ollama 7B (8) |
|---|---|
| Candidates | 13 |
| Refusals | 3 (ids 1, 3, 23), all correct |
| Spark errors | 0 |
| SQL error rate (of executed) | 0 of 10 = 0 % |
| Values correct | 2, 4, 6, 20, 21, 29 |
| Partly correct | 25 (2022 right, the 2021 value equals the 2022 value and is not verified), 26 (2023 right, 2022 is NULL) |
| Wrong | 5 (share of days without sales 2021 = 0.15014, hand check gives 0), 7 (compares 2021 with 2020, not the last year) |

- Compared with run 7d: Spark errors 1 → 0, wrong values 3 → 2, partly correct 2 → 2.
- The gain cannot be credited to the shape rules. None of the rules fired in run 8, so the difference is most likely run-to-run variance.
- The remaining errors are wrong values, not syntax: a wrong comparison year (ID 7), a wrong daily count (ID 5), a missing column (ID 26). Shape rules cannot catch these.
- Limit: one run, 10 values, checked by one person. A second run with the same rules is needed before drawing a conclusion.

## Entity questions (2026-12-05): models and brands
- Problem: "How many different models were sold in Montreal in 2023?" went to the units template and returned 7,764 (units). The question asks for a count of models.
- Fix in `modules/agents/adapters.py`: `entity_intent()` sends questions with "which", "list", "different", "model", "brand", "dealer" (also French) to the SQL route before any KPI pattern or city template. Prompt rules in `modules/agents/sql_gen.py`: `COUNT(DISTINCT m.model)`, `COUNT(DISTINCT m.brand)`, `COUNT(DISTINCT dl.dealer_id)`, and a list as `SELECT m.model ... GROUP BY m.model`.
- Run: `python scripts/gen_sql_candidates.py data/eval/entity_testset.csv data/eval/sql_candidates_entity.csv`. LLM from `LLM_PROVIDER` in `.env`: local (Ollama `qwen2.5:7b-instruct`).
- Guard: 3 of 3 passed. Spark (Databricks): 3 of 3 ran without error.

| ID | Question | Statement | Result (Databricks, 2026-12-05) | Plausibility check |
|---|---|---|---|---|
| 1 | How many different models were sold in Montreal in 2023? | `COUNT(DISTINCT m.model)` | 8 | Equals the number of rows in ID 2 |
| 2 | Which models were sold in Montreal in 2023? | `GROUP BY m.model` | 8 rows: S-Class, F-150, CLS, Model Y, Model X, CLA, C-Class, A-Class | 8 rows, same as ID 1 |
| 3 | Which brands were sold in Montreal in 2023? | `GROUP BY m.brand` | 3 rows: Ford, Mercedes-Benz, Tesla | Brand split matches the model names: 5 Mercedes-Benz, 1 Ford, 2 Tesla |

- Live test in the chatbot (2026-12-05, Anthropic): brands Ford, Mercedes-Benz, Tesla, correct. Model list: 8 models, the same as in Databricks. The summary said it could not confirm Montreal and 2023, because it only received the rows, not the filters. This was a gap in the summary input, not a wrong value.
- Fix (2026-12-05): the summary gets the WHERE conditions of each statement as `filters` (`modules/agents/summary.py`). The SQL itself is still not passed on, and the number check is unchanged. Unit tests: 12 passed.
- Re-test (2026-12-05, Anthropic, chatbot): the summary now names Montreal and 2023 and lists the 8 models correctly.
- Limit: one run, 3 questions. The brand split is checked by the model names only, not against `gold_dim_model`. The values were not compared with a second query.
- Limit: the test calls the SQL generator directly, not the router. The routing to the SQL route (`entity_intent()`) is covered by unit tests only, not by a live agent run.

## Live test (2026-11-23): city questions
- Question "How many units were sold in Montreal in 2023?" went to the KPI tool, which has no city filter. The page showed 162,430, the company total. The answer was wrong and not flagged.
- Fix (2026-11-23): the KPI path refused questions with a city name (`city_in_question()` in `modules/agents/adapters.py`). Replaced on 2026-11-26, see below.
- Direct SQL test (not through the router): the generated statement joined `f.dealer_key = l.location_key`, which is the wrong key. Result: 2,319 units for Montreal 2023, about 1.4 % of the year. Expected: roughly 6 % per city. Spark accepted the statement, so the value error was not visible to the guard.
- Fix in the prompt: explicit join path fact, `gold_dim_dealer`, `gold_dim_location`.
- Value check of the corrected statement (2026-11-26, Databricks): Montreal 2023 = 7,764 units. Check: grouped by city, all 17 cities sum to 162,430, the company total. No rows lost, no NULL city. The first value (2,319) was wrong.
- 2026-11-26: city questions go to the SQL route. Reason: the corrected prompt passed the 5-question unit test (`scripts/eval_city.py`) in two runs, all 5 `match`. Ratio test (`data/eval/city_ratio_testset.csv`: revenue per car, discount per unit, lead to test drive rate): all 5 `match` in one run. The first run showed 3 mismatches, caused by the result extraction in the script (it read the first numeric column, not the KPI). Fixed in the script, prompt unchanged. Limits: one model, 10 questions, one person, one run for the ratio set.
- 2026-12-01: city KPIs with a known template (units, revenue, revenue per unit, discount per unit, lead to test drive rate) use fixed SQL (`CITY_KPI_SQL` and `city_statement()` in `modules/agents/adapters.py`), not LLM SQL. Ratio test: 5 of 5 `match`. The LLM version had failed on Montreal (final_price instead of revenue) and Gatineau (AVG instead of weighted sum) in the run before. Limits: the same 5 questions, one run, one person.

## City test set, large (2026-12-07): four KPIs
- Test set: `data/eval/city_testset_large.csv`, 204 questions. Four KPIs for all 17 cities in 2023, 2024 and 2025: units sold (`units_sold`), average revenue per car (`avg_revenue_per_unit`), average discount per unit (`avg_discount_per_unit`) and lead to test drive rate (`lead_to_test_drive_rate`).
- Reference: `data/eval/city_reference_query.sql`, one GROUP BY on city and year in Databricks. It does not use the templates in `modules/agents/adapters.py`, but it uses the same Gold tables.
- Run: `python scripts/eval_city.py data/eval/city_testset_large.csv`, which writes `data/eval/city_results_large.csv`. Fixed templates, no LLM.
- Check of the reference: the sum over all cities equals the company total for units in each year (2023: 162,430; 2024: 213,992; 2025: 157,149). The reference for units and revenue per car was the same in two runs.
- Result: 204 of 204 match the reference (51 per KPI). 0 mismatches.
- Limits: one run, one person. Template and reference use the same tables, so an error in the Gold tables would be in both. The conversion rate has no total check yet, only the per-city values.

## Next steps
0. City path: done with fixed templates (2026-12-01). Large set: 204 of 204 match (2026-12-07) for all four city KPIs. Open: a second city set with other years, to test the templates beyond 2023 to 2025.
1. Prompt rules added after the value check (2026-11-21): always aggregate, year over year via `d.year - 1` in one row, and `CANNOT_ANSWER` for undefined metrics. Unit tests: 36 passed, 1 skipped.
2. Definitions: "deals closed" and "ventes" = units (done, verified with Claude in run 7b). "Earnings" removed (no other income in the data). "Gross take" refused as undefined. Done and verified in run 7c (refusals for IDs 1, 3).
3. Ollama runs: run 7d and run 8 done with the same prompt family. Run 8 had 0 Spark errors and 2 wrong values. A third Ollama run is open, to measure the variance between runs before drawing conclusions.
4. Ollama wrong values: open. Shape rules are in place (2026-12-05), but they did not change the wrong values in run 8. Next option: fixed templates for year over year (ID 7 type) and for share of days (ID 5 type), as in the city path.
5. Notebook `04_sql_eval.md`: empty statements count as refusals. Done in the notebook file; the Databricks cell was replaced for run 8.
6. Test drive definition: written in docs/07 (`test_drives_booked`, 378,980 for 2024). Done.
7. Model card: add both models, the settings and the retry. Open.
8. Routing stays at 77 % on set 4. No keyword changes until a new test set exists.
9. Entity questions: 3 of 3 plausible in Databricks (2026-12-05). Chatbot test with Anthropic passed for brands, the model list and the summary with filters (re-test 2026-12-05). Open: the same test with the local model, and a larger entity set with dealers and other cities.