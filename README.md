# PizzaBot Batna

A chat bot that takes pizza orders and answers menu questions for three **fictional** pizzerias in Batna,
in French, arabizi, Arabic script or a mix. The language model parses and talks; Python decides and calculates.

## Install and launch (4 commands)

Prerequisite: Python 3.10+ and [Ollama](https://ollama.com/download), running.

```bash
pip install -r requirements.txt
ollama pull qwen2.5:7b
ollama pull bge-m3
python app.py
```

Open the printed address. No GPU on your machine: use `notebooks/colab.ipynb`, or any OpenAI-compatible API
(embeddings then still come from Ollama, or from `EMBED_BACKEND=st` after `pip install sentence-transformers`):

```bash
export LLM_BACKEND=openai LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...   # never commit the key
```

## Evaluate

```bash
python -m pytest                        # engine, guards, harness (no model needed)
python scripts/evaluate.py --judge      # 15 questions x (RAG, full menu) + 15 orders -> results/
# check the grades: put 1 or 0 in the "manual" column of results/manual_grades.csv
python scripts/evaluate.py --regrade
python scripts/make_report.py           # docs/results_sheet.pdf and docs/slides.pptx
```

Grade priority: manual, then LLM judge, then automatic check. Excel with a French locale may save the CSV with `;`: that is accepted.
To choose the three reported failures, read `results/failures.md` and write `results/failures_selected.json`:

```json
[
  {
    "id": "q03",
    "mode": "rag",
    "what": "what happened",
    "cause": "why, after checking"
  }
]
```

## How it works

```
message -> LLM (JSON actions) -> guards -> OrderSession (menu check, state, totals) -> template reply
question -> retrieve top-k chunks (RAG)  or  all chunks (baseline) -> LLM answers from that text only
```

| Path                                                                                 | Content                                                                      |
| ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `data/`                                                                              | one JSON per restaurant + readable FAQ text files                            |
| `tests/`                                                                             | **frozen** test set (see `tests/README.md`; hashes in `tests/FROZEN.sha256`) |
| `src/pizzabot/order_state.py`, `pricing.py`, `data.py`, `schema.py`                  | deterministic order engine                                                   |
| `src/pizzabot/bot.py`, `actions.py`, `guards.py`, `replies.py`, `lang.py`            | conversation layer                                                           |
| `src/pizzabot/qa.py`, `rag.py`, `corpus.py`, `embeddings.py`, `prompts.py`, `llm.py` | menu questions and models                                                    |
| `src/pizzabot/evaluation.py`, `prices.py`, `scripts/evaluate.py`                     | measurements                                                                 |
| `unit_tests/`                                                                        | tests; `oracle.py` is a scripted stand-in used only to test the plumbing     |

Order: `COLLECTING -> MISSING_INFO -> RECAP -> CONFIRMED`. An order is confirmed only if the customer says yes,
in so many words, to the summary they were shown; any change requires a new summary.

## Known limits

- The restaurant and the day are chosen in the interface (the order tests set them the same way).
- One restaurant per order, delivery only, nothing can change after confirmation.
- Order replies are templates; language detection is a simple heuristic (mixed messages usually get arabizi).
- The yes/no check is a word list: an unusual way of agreeing is ignored and the bot asks again.
- 15 + 15 cases are a small sample. See the results sheet for the rest.

## AI use declaration :

AI was used routinely in the making of this project. Its uses varied and mixed heavily with human input.

## Team:

This project was realised by Abdelaziz Salem and Ouail Bouchelagem