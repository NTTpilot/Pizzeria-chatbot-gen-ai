"""Runs everything: 15 questions x (RAG, full menu) + 15 order conversations.

  python scripts/evaluate.py                      # Ollama, default models
  python scripts/evaluate.py --judge              # add an LLM judge (check it by hand!)
  python scripts/evaluate.py --regrade            # after filling results/manual_grades.csv (no model calls)
"""
import argparse
import csv
import datetime as dt
import io
import json

from _common import ROOT

from pizzabot import evaluation as ev
from pizzabot.embeddings import make_embedder
from pizzabot.llm import LLMError, make_llm
from pizzabot.rag import DEFAULT_TOP_K, Retriever

OUT = ROOT / "results"


# Writes or exports csv.
def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


# Handles read manual.
def read_manual():
    path, grades = OUT / "manual_grades.csv", {}
    if path.exists():
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            sample = fh.read()
        delimiter = ";" if sample.split("\n")[0].count(";") > sample.split("\n")[0].count(",") else ","
        for row in csv.DictReader(io.StringIO(sample), delimiter=delimiter):
            v = (row.get("manual") or "").strip().lower()
            if v in ("1", "correct", "yes", "oui", "true"):
                grades[(row["mode"], row["id"], row["answer_key"])] = True
            elif v in ("0", "incorrect", "no", "non", "false"):
                grades[(row["mode"], row["id"], row["answer_key"])] = False
    return grades


# (Re)write the sheet a human fills in, keeping grades already given for unchanged answers.
def grading_sheet(res, manual):
    """(Re)write the sheet a human fills in, keeping grades already given for unchanged answers."""
    rows = []
    for mode, qs in res["qa"].items():
        for r in qs:
            k = (mode, r["id"], r["answer_key"])
            rows.append([mode, r["id"], r["answer_key"], r["question"], r["expected"], r["answer"], r["auto"],
                         (r["judge"] or {}).get("correct", ""), {True: "1", False: "0"}.get(manual.get(k), "")])
    write_csv(OUT / "manual_grades.csv",
              ["mode", "id", "answer_key", "question", "expected", "answer", "auto", "judge", "manual"], rows)


# Handles cause of.
def cause_of(row):
    if row["facts_missing_from_context"] and row["mode"] == "rag":
        return f"retrieval miss: {row['facts_missing_from_context']} not in the retrieved chunks"
    if row["invented_prices"]:
        return f"generation: price(s) {row['invented_prices']} not in the corpus"
    return "generation or language understanding: the information was in the context (read the answer)"


# Handles order cause.
def order_cause(row):
    codes = sorted({e["code"] for t in row["transcript"] for e in t["errors"]})
    return f"wrong {', '.join(row['differences'])}" + (f"; engine messages: {', '.join(codes)}" if codes else "") + \
        " (compare model_output with the customer message in results.json)"


# Handles report.
def report(res):
    manual = read_manual()
    res["summary"] = {"qa": {m: ev.summarize_questions(r, manual) for m, r in res["qa"].items()}}
    if res["orders"]:
        res["summary"]["orders"] = ev.summarize_orders(res["orders"])
    grading_sheet(res, manual)
    md = ["# Evaluation results", "", f"Run: {res['meta']['date']} · model `{res['meta']['model']}` "
          f"({res['meta']['backend']}) · embeddings `{res['meta']['embedder']}` · top-k {res['meta']['top_k']}", ""]
    if res["meta"]["embedder"].startswith("lexical"):
        md += ["**WARNING: lexical fallback embeddings. Do not report these numbers as the system's results.**", ""]
    if res["qa"]:
        s = res["summary"]["qa"]
        modes = list(s)
        md += ["| Questions | " + " | ".join(modes) + " |", "|---|" + "---|" * len(modes)]
        for label, key in (("Correct", "correct"), ("Ungraded (grade by hand)", "ungraded"),
                           ("Graded by", "graded_by"), ("Invented prices", "invented_prices"),
                           ("Mean prompt tokens", "mean_prompt_tokens"), ("Mean answer tokens", "mean_completion_tokens"),
                           ("Mean latency (s)", "mean_latency_s")):
            cells = [f"{s[m][key]}/{s[m]['total']}" if key == "correct" else str(s[m][key]) for m in modes]
            md.append(f"| {label} | " + " | ".join(cells) + " |")
        for m in modes:
            if s[m]["judge_auto_disagreements"]:
                md.append(f"\nCheck by hand ({m}): judge and automatic rule disagree on {s[m]['judge_auto_disagreements']}")
    if res["orders"]:
        o = res["summary"]["orders"]
        md += ["", "| Orders | value |", "|---|---|", f"| Exact tickets | {o['exact']}/{o['total']} |",
               f"| Exact among those with a modification | {o['with_modification']} |",
               f"| Expected refusals actually made | {o['refusals_made']} |",
               f"| By language | {', '.join(f'{k} {v}' for k, v in o['by_language'].items())} |"]
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    write_csv(OUT / "orders.csv", ["id", "lang", "exact", "differences", "refused", "extra_confirm"],
              [[r["id"], r["lang"], r["exact"], " ".join(r["differences"]), r["refused"], r["extra_confirm_used"]]
               for r in res["orders"]])

    fails = ["# All failures (choose 3 real ones for failures_selected.json; verify each cause yourself)", ""]
    for r in res["orders"]:
        if not r["exact"]:
            fails += [f"## {r['id']} ({r['lang']})", f"Suggested cause: {order_cause(r)}"]
            for t in r["transcript"]:
                fails += [f"- user: {t['user']}", f"  - actions: `{json.dumps(t['actions'], ensure_ascii=False)}`"]
            fails.append("")
    for mode, qs in res["qa"].items():
        for r in qs:
            if ev.verdict(r, manual)[0] is False:
                fails += [f"## {r['id']} [{mode}] ({r['lang']})", f"Q: {r['question']}", f"Expected: {r['expected']}",
                          f"Got: {r['answer']}", f"Suggested cause: {cause_of(r)}", ""]
    (OUT / "failures.md").write_text("\n".join(fails) + "\n", encoding="utf-8")
    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "\n".join(md))
    print(f"\nWritten to {OUT}/ (summary.md, results.json, manual_grades.csv, orders.csv, failures.md)")


# Runs the main program entry point.
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["qa", "orders"])
    ap.add_argument("--model")
    ap.add_argument("--embed-backend", choices=["ollama", "st", "lexical"])
    ap.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    ap.add_argument("--judge", action="store_true", help="grade answers with an LLM judge too")
    ap.add_argument("--judge-model", help="defaults to the same model")
    ap.add_argument("--regrade", action="store_true", help="recompute tables from results.json + manual grades")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.regrade:
        path = OUT / "results.json"
        if not path.exists():
            raise SystemExit("No results/results.json yet: run the evaluation first.")
        report(json.loads(path.read_text(encoding="utf-8")))
        return
    try:
        llm = make_llm(args.model)
        retriever = Retriever(make_embedder(args.embed_backend), top_k=args.top_k)
        judge = make_llm(args.judge_model or args.model) if args.judge else None
        res = {"meta": {"date": dt.datetime.now().isoformat(timespec="minutes"), "model": llm.model,
                        "backend": llm.backend, "embedder": retriever.embedder.name, "top_k": args.top_k,
                        "judge": judge.model if judge else None,
                        "test_hashes": {n: ev.file_hash(ROOT / "tests" / n) for n in ("questions.json", "orders.json")}},
               "qa": {}, "orders": []}
        if args.only != "orders":
            for mode in ("rag", "full"):
                res["qa"][mode] = ev.run_questions(llm, retriever, mode, judge)
        if args.only != "qa":
            res["orders"] = ev.run_orders(llm, retriever)
    except LLMError as e:
        raise SystemExit(f"Evaluation stopped, nothing written: {e}")
    report(res)


if __name__ == "__main__":
    main()
