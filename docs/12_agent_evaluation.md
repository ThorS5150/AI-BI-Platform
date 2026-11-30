# 11 Agent Evaluation

## Test sets
- `data/eval/agent_testset.csv` (set 1): 30 questions (26 English, 4 French). Written before run 1 by the same author as the router. Used for tuning since run 3.
- `data/eval/agent_testset_independent.csv` (set 2): 30 questions (24 English, 6 French). Written after run 1. Used for tuning since run 3.
- `data/eval/agent_testset_holdout.csv` (set 3): 30 questions (24 English, 6 French). Written before run 3. Its baseline misses were seen before the keyword change, so it is not a clean test.
- `data/eval/agent_testset_set4.csv` (set 4): 30 questions (24 English, 6 French). Written after the router v2 change, without changing the router afterwards. This is the cleanest set so far, but the same author wrote it and knows the keyword lists. It contains 13 KPI questions, of which 10 are pure KPI questions and 3 are mixed (KPI and policy).
- `data/eval/city_testset.csv` (city unit set): 5 questions on units sold per city in 2023. Expected values from a grouped query, checked by summing to the company total (162,430).
- `data/eval/city_ratio_testset.csv` (city ratio set): 5 questions on revenue per car, discount per unit and lead to test drive rate per city in 2023. Expected values from manual SQL in Databricks.

Each row has the question and the expected tool set. Several tools are separated by `;`.

## Metrics
- **Routing accuracy:** share of questions where the predicted tool set equals the expected set exactly.
- **Precision and recall per tool:** kpi, forecast, rag.
- **SQL error rate:** share of generated SQL candidates that fail the guard or Spark. "Ok" means Spark accepted the statement. It does not mean the result is correct.
- **Value error rate:** share of statements whose result is wrong, unsupported or contradicts another statement. Checked by hand against the question, the catalog and the other results. A refusal (`CANNOT_ANSWER`) for an undefined metric counts as correct.

## Target
From docs/01: the agent selects the correct tool in at least 80 % of test questions.

## Scripts and notebook
- `scripts/eval_agent.py [testset.csv] [results.csv]`: routing evaluation. Needs no Databricks, no model and no langgraph.
- `scripts/gen_sql_candidates.py [testset.csv] [candidates.csv]`: generates SQL for the KPI questions with the local model (`LLM_PROVIDER` in `.env`). Writes `data/eval/sql_candidates.csv`.
- `scripts/eval_city.py [testset.csv]`: runs a city test set through the SQL route in Databricks and compares each value with the expected one (tolerance 1e-4 relative). Writes `data/eval/city_results.csv` or `city_ratio_results.csv`.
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
| Run | Test set | Model | Candidates | Guard failures | Spark errors | SQL error rate | Note |
|---|---|---|---|---|---|---|---|
| 5 | set 4, KPI questions | local model from `.env` | 13 | 0 | 3 | 23 % (3/13) | before prompt and question changes |
| 6 | set 4, KPI questions | local model from `.env` | 13 | 0 | 0 | 0 % (0/13) | after kpi_part() and join hint |

Breakdown of run 5:
- Pure KPI questions (10): all 10 ran in Spark. Spark accepted them, values not checked.
- Mixed questions (3, KPI plus policy): all 3 failed.
  - Id 20 "revenue of 2024 and the delivery policy": invented GROUP BY with an aggregate (`GROUP_BY_AGGREGATE`).
  - Id 21 "units sold in 2022 and the warranty cover": invented column `d.warranty_cover` (`UNRESOLVED_COLUMN`).
  - Id 23 "margin per car in 2023 and the financing rules": `f.model` used, but `model` lives in `gold_dim_model`. The join is missing (`UNRESOLVED_COLUMN`). "Margin" is not in the KPI catalog.

Cause: the generator receives the whole question, including the policy part. The question about policy confuses the SQL prompt.

## Run 6 (2026-11-21): changes and result
- Changes after run 5: `kpi_part()` in `modules/agents/sql_gen.py` keeps only the clauses without policy words, and `scripts/gen_sql_candidates.py` passes that KPI part to the generator. The SQL prompt has the join hint `f.model_key = m.model_key` for model attributes and the rule "Never invent a column".
- Unit tests before the run: 34 passed, 1 skipped (LangGraph not installed in the sandbox).
- Result: 13 of 13 statements ran in Spark. Run 5 had 3 failures. All three mixed questions (ids 20, 21, 23) now pass, because the policy clause no longer reaches the generator.
- Value check (by hand, 2026-11-21): the SQL error rate of 0 % does not mean the answers are right.

| Verdict | Count | IDs | Reason |
|---|---|---|---|
| Consistent | 6 | 1, 20, 21, 25, 26, 29 | Same value in two statements, or the arithmetic checks out (ID 29: 378,980 / 859,268 = 0.441) |
| Plausible, not verified | 3 | 2, 3, 5 | No second source. "Deals closed" and "gross take" are not defined in the catalog |
| Wrong | 3 | 4, 7, 23 | ID 4: raw rows, no aggregation. ID 7: "year over year" compares with the previous month. ID 23: "margin" is not in the data, the value −388.93 is meaningless |
| Contradictory | 1 | 6 | Test drives 2024 = 471,304 here, but 378,980 in ID 29. One of them uses another definition |

- Value error rate, run 6: 4 of 13 (31 %) wrong or contradictory. Not comparable with run 5, because run 5 did not check values.
- Limit: one model run, 13 statements, values checked by one person.

## Live test (2026-11-23): city questions
- Question "How many units were sold in Montreal in 2023?" went to the KPI tool, which has no city filter. The page showed 162,430, the company total. The answer was wrong and not flagged.
- Fix (2026-11-23): the KPI path refused questions with a city name (`city_in_question()` in `modules/agents/adapters.py`). Replaced on 2026-11-26, see below.
- Direct SQL test (not through the router): the generated statement joined `f.dealer_key = l.location_key`, which is the wrong key. Result: 2,319 units for Montreal 2023, about 1.4 % of the year. Expected: roughly 6 % per city. Spark accepted the statement, so the value error was not visible to the guard.
- Fix in the prompt: explicit join path fact, `gold_dim_dealer`, `gold_dim_location`.
- Value check of the corrected statement (2026-11-26, Databricks): Montreal 2023 = 7,764 units. Check: grouped by city, all 17 cities sum to 162,430, the company total. No rows lost, no NULL city. The first value (2,319) was wrong.
- 2026-11-26: city questions go to the SQL route. Reason: the corrected prompt passed the 5-question unit test (`scripts/eval_city.py`) in two runs, all 5 `match`. Ratio test (`data/eval/city_ratio_testset.csv`: revenue per car, discount per unit, lead to test drive rate): all 5 `match` in one run. The first run showed 3 mismatches, caused by the result extraction in the script (it read the first numeric column, not the KPI). Fixed in the script, prompt unchanged. Limits: one model, 10 questions, one person, one run for the ratio set.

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
| Consistent values | 3 (20, 21, 26), 1 partly (2, main value ok, NULL columns) | 4 (6, 20, 21, 26) |
| Plausible, not verified | 0 | 3 (4, 7, 25) |
| Wrong | 3 (4 sum of stock, 25 units instead of revenue, 29 conversion 21.4) | 1 (29 conversion 0.249 = units / leads) |
| Open | 1 (5) | 1 (5) |
| Definition open | 2 (1 earnings, 3 gross take) | 0 |

- Value error rate: Ollama 3 of 10 (30 %), Claude 1 of 9 (11 %), plus open ID 5 for both.
- ID 5 (share of days without sales 2021): Ollama 0.150, Claude 0. The two runs disagree and the data decides. Day-based vs row-based counting is one possible cause.
- Same question, different answers: ID 26 Ollama's extra column `total_units_sold_2023` = 297,541 contradicts its own 162,430 in the same row.
- Claude's refusals depend on the definition decision for "earnings", "deals closed" and "gross take". Refusing is correct as long as these are not in the catalog.
- Limit: one run per model, 13 questions, values checked by one person. Not independent.

Next steps for Run 7:
- ID 5: hand check in Databricks, day-based (all days of 2021 in `gold_dim_date`, days with total units 0 divided by 365).
- Definitions: decide on "earnings", "gross take", "deals closed" (refuse or map). Decide "ventes" = revenue (catalog) in the prompt.
- Conversion: define in the prompt as test drives / online leads (0.441 for 2024).
- Notebook: skip empty statements and count them as refusals, not as Spark errors.
- Model card: add both models, the settings and the retry.

## Limits
- **Holdout is not clean.** Set 3 was written before the keyword change, but I saw its baseline misses first. Its 97 % is optimistic. Set 4 gives the realistic picture: 77 %.
- **Sets 1 and 2 are tuned.** Their 100 % says nothing about unseen questions.
- **Each set is small.** 30 questions per set. One question moves the routing accuracy by 3.3 points. The SQL sample is 13 candidates.
- **SQL correctness is not measured.** "Ok" means Spark accepted the statement, not that the number is right.
- **Keyword routing does not generalize well.** Each set has shown new synonyms and French words that are missing from the lists.

## Next steps
0. City path: done (2026-11-26). Unit test set passed twice, ratio test set passed once, all 10 `match`. Still open: repeat the ratio set in a second run, and build a larger city set, before city ratios are trusted in general.
1. Prompt rules added after the value check (2026-11-21): always aggregate, year over year via `d.year - 1` in one row, and `CANNOT_ANSWER` for undefined metrics. Unit tests: 36 passed, 1 skipped.
2. Run 7: see the section above. Open: ID 5, the definitions, the notebook fix.
3. Decide the definition of "test drive" (ID 6 vs. ID 29) and write it into docs/07. Data now points to `test_drives_booked`: 378,980 in 2024, consistent in Run 6 (ID 29) and Run 7 (Claude ID 6). Until the decision is written down, the value of ID 6 is not counted as correct.
4. Routing stays at 77 % on set 4. No keyword changes until a new test set exists.