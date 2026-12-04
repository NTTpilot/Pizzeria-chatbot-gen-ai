# Evaluation results

Run: 2026-12-03T10:05 · model `qwen2.5:7b` (ollama) · embeddings `ollama:bge-m3` · top-k 8

| Questions | rag | full |
|---|---|---|
| Correct | 10/15 | 11/15 |
| Ungraded (grade by hand) | 0 | 0 |
| Graded by | {'judge': 13, 'manual': 2} | {'judge': 15} |
| Invented prices | 0 | 0 |
| Mean prompt tokens | 787.87 | 7102.47 |
| Mean answer tokens | 26.47 | 27.93 |
| Mean latency (s) | 1.05 | 1.15 |

Check by hand (rag): judge and automatic rule disagree on ['q11']

| Orders | value |
|---|---|
| Exact tickets | 14/15 |
| Exact among those with a modification | 6/7 |
| Expected refusals actually made | 2/3 |
| By language | ar 2/2, arabizi 4/4, fr 6/6, mixed 2/3 |
