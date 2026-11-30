# Presentation (10-15 min)

| Min | Content |
|---|---|
| 0-1 | Problem (slide 1) |
| 1-4 | Architecture and design choices (slides 2-3) |
| 4-6 | Results, RAG vs. pasting (slides 4-5) |
| 6-8 | Three failures (slide 6) |
| 8-12 | Live demo |
| 12-13 | Limits and conclusion (slides 7-8) |

## Live demo (restaurant Pizza Timgad, day mardi)
Try each line during rehearsal first; a real model can misread any of them.
1. `wach kayen f la pizza Kefta 3and Le Four d'Or ?` (question)
2. `nheb 2 pizza Pepperoni M w tacos` (order + refusal)
3. `na7i zitoun men la pizza` (ingredient removal)
4. `finalement wa7da brk, w kbira` (two modifications)
5. `l'adresse: 7 rue des Roses, 5 Juillet. 0550 11 22 33` (contact, recap with free drink)
6. `ma3lich, zid frites` (change after recap: new recap)
7. `ih confirmi`

## Before the day
- [ ] Record the whole demo (backup if Colab disconnects).
- [ ] Models downloaded, app started 15 minutes early.
- [ ] 20-minute swap: each person explains someone else's module.

## Questions to be able to answer
- Why can't the model change a price? (`pricing.py`; templates in `replies.py`)
- What happens if the model says "confirm" but the customer did not? (`guards.py`, `OrderSession.confirm`)
- How is "exact order" measured? (`evaluation.compare_ticket`)
- Why does Ollama need `num_ctx`? (otherwise the full-menu prompt is silently cut)
- Where does RAG fail and why? (`results/failures.md`)
