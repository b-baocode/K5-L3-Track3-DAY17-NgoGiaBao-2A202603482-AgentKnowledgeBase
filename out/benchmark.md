# Benchmark results

25 questions · generator = MODEL_STRONG (`gemini-3.5-flash-lite`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 0.3 / 2.5 · fast 0.25 / 1.5

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 36% | 0% | 2.17 | 1.0 | 41 / 85 | 0.0002 | 0 |
| flat | 96% | 93% | 2.68 | 1.0 | 1057 / 68 | 0.0005 | 0 |
| agentic | 98% | 92% | 9.13 | 2.3 | 2307 / 135 | 0.0009 | 0 |
| wiki | 72% | 100% | 4.42 | 1.0 | 2425 / 51 | 0.0009 | 0 |
| graph | 76% | 75% | 3.96 | 1.0 | 2627 / 49 | 0.0009 | 0 |
| hybrid | 88% | 98% | 4.28 | 1.0 | 2849 / 57 | 0.0010 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 50% | 75% | 100% | 75% | 50% | 50% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 17% | 100% | 100% | 67% | 67% | 100% |
| multi_hop (n=4) | 38% | 100% | 100% | 88% | 50% | 75% |
| single_hop (n=13) | 38% | 100% | 100% | 62% | 88% | 96% |
| unanswerable (n=2) | 50% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 132 | 193446 / 45237 | 699.4 | 0.144 |
| graph | 110 | 147863 / 26127 | 289.4 | 0.1097 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q03 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q04 | single_hop | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q05 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q07 | aggregation | 0.5 | 0.5 | 1.0 | 1.0 | 0.0 | 0.0 |
| q08 | single_hop | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q09 | cross_component | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q10 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q12 | single_hop | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q13 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 0.0 | 1.0 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q15 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q16 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q17 | multi_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| q18 | multi_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q19 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.5 | 0.5 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q21 | aggregation | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q22 | single_hop | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q23 | multi_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q24 | unanswerable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
