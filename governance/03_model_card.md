# 03 Model Documentation (Model Card)

## Model
- **Registry name:** `workspace.platform.demand_forecast_lgbm`
- **Alias in use:** `champion`
- **Version:** see the Unity Catalog model registry. The version number is not copied here, because it changes with each registration.
- **Algorithm:** LightGBM, one global model across 186 dealer-model series, Poisson objective
- **Experiment:** MLflow run `lgbm_poisson_v1` in `/Users/<user>/ai-bi-forecast`

## Purpose
Weekly forecast of units sold per dealer and vehicle model, for 12 weeks ahead. Batch output in `workspace.platform.gold_forecast_weekly` (column `forecast_units_rounded` for display, `forecast_units` for totals). The model does not run live.

## Training data
- Synthetic dataset (see docs/04_datenquelle.md).
- Gold table `gold_weekly_sales`: 186 series, weeks 2020 to 2025.
- Training: 2020 to 2024. Early stopping on 2024. Test: 2025.

## Metrics (test year 2025, 12-week rolling origin)
Primary metric: WAPE. Lower is better.

| Level | Baseline WAPE (8-week moving average) | LightGBM WAPE |
|---|---|---|
| Dealer-model | 0.3412 | 0.3214 |
| Model | 0.2873 | 0.2450 |
| Dealer | 0.2935 | 0.2546 |

One-step-ahead results are in docs/10. MAE is not reported in this card.

## Intended use
Planning input for analysis and dashboards. Not used for automatic ordering or pricing decisions.

## Limits
- Synthetic data. No statement about real markets.
- The 2025 sales decline is caused by a factor that is not in the data. The model does not predict it.
- Sales in 2025-03-31 to 2025-04-21 are limited by stock shortages (censored demand). These weeks are in the training data. Decision open (docs/10).
- One test year and one training run. Results may change with another year or another seed.
- No external factors (interest rates, events, promotions beyond the data).
- The registered model has no signature. MLflow reports a warning for the categorical columns.
- Not validated beyond the 2025 test year.

## Agent LLMs (SQL generation, numeric summary, RAG answer)
The LLM in the chat agent is a separate component from the forecast model above. The user picks the provider per question in the Streamlit page. The default comes from `LLM_PROVIDER` in `.env`.

| Provider | Model | Settings | Status |
|---|---|---|---|
| `local` (Ollama) | `qwen2.5:7b-instruct` (`LLM_MODEL`) | `num_predict` 300, temperature 0 | Used in the evaluation (runs 5 to 8) |
| `huggingface` | `meta-llama/Llama-3.3-70B-Instruct` (`HF_MODEL`) | `max_tokens` 300, temperature 0.01 | Access granted 2026-12-02. Calls return `402 Payment Required` without Inference Providers credits. Not tested end to end. |
| `anthropic` | `claude-haiku-5-5` (`ANTHROPIC_MODEL`) | `max_tokens` 1024, no temperature (the API rejects it for this model) | Used in the evaluation (runs 7b and 7c) and