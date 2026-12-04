"""Builds docs/results_sheet.pdf (max 2 pages) and docs/slides.pptx (8 slides) from results/results.json.
Without results, the result areas say PENDING - numbers are never typed by hand.
Optional results/failures_selected.json: [{"id": "q03", "mode": "rag", "what": "...", "cause": "..."}]  (3 entries;
for an order use "mode": "orders")."""
import json
import re

from _common import ROOT

from pizzabot import evaluation as ev
from pizzabot.corpus import build_chunks
from pizzabot.data import load_restaurants
import evaluate

DOCS, OUT = ROOT / "docs", ROOT / "results"

PROBLEM = ("Customers in Batna order and ask about menus in French, arabizi, Arabic script or a mix. The bot must take "
           "orders, answer menu questions for 3 (fictional) pizzerias, never invent a price and never confirm without an explicit yes.")
CHOICES = [
    ("LLM parses, Python decides", "The model only emits JSON actions; menu validation, state and money are Python, so totals cannot be hallucinated."),
    ("Templated order replies", "Recaps and refusals are generated from engine state (fr / arabizi / ar). Less natural, but every price shown is computed."),
    ("Confirmation gate", "A yes counts only for the summary the customer saw, and the message must contain an explicit yes."),
    ("Model: {model}", "Open-weights, multilingual, small enough for one consumer or Colab GPU; temperature 0. Swappable by one variable."),
    ("Embeddings: {embedder}", "Multilingual, so a darja or Arabic question can be matched with French menu text."),
    ("One chunk per item / FAQ", "A price stays attached to its dish and restaurant; exact search in FAISS (about {chunks} chunks)."),
    ("Same data for both methods", "The baseline pastes all chunks with the same instructions, so only retrieval differs."),
]
LIMITS = [
    "Fictional menus and only 15 + 15 test cases: one case is 6.7 points, so small differences mean little.",
    "Test set frozen before the LLM layer, but the same AI assistant that wrote that layer had read it: prompt examples do not copy test turns, yet this is not a blind evaluation.",
    "Invented-price metric misses a real price attached to the wrong dish; the automatic accuracy check only looks for key facts.",
    "Top-k retrieval is a weak fit for questions that compare all menus (cheapest, most expensive).",
    "The corpus is small, so pasting everything is feasible here; the comparison says nothing about much larger menus.",
    "One restaurant per order, delivery only, order day chosen by hand, no change after confirmation. Order tests preselect the restaurant.",
]


# Handles load.
def load():
    path = OUT / "results.json"
    if not path.exists():
        return None
    res = json.loads(path.read_text(encoding="utf-8"))
    if res["meta"]["backend"] == "scripted" or res["meta"]["embedder"].startswith("lexical"):
        raise SystemExit("These results come from a stand-in (scripted model or lexical embeddings); not reportable.")
    for name, digest in res["meta"]["test_hashes"].items():
        if ev.file_hash(ROOT / "tests" / name) != digest:
            raise SystemExit(f"{name} differs from the file used in the run: re-run the evaluation.")
    manual = evaluate.read_manual()
    res["summary"] = {"qa": {m: ev.summarize_questions(r, manual) for m, r in res["qa"].items()}}
    if res["orders"]:
        res["summary"]["orders"] = ev.summarize_orders(res["orders"])
    res["_manual"] = manual
    return res


# Handles results rows.
def results_rows(res):
    s = (res or {}).get("summary", {})
    qa, o = s.get("qa", {}), s.get("orders")
    cell = lambda m, f: f(qa[m]) if m in qa else "PENDING"
    rows = [["Measurement", "RAG", "Full menu in prompt"]]
    for label, f in (("Answer accuracy", lambda x: f"{x['correct']}/{x['total']}" + (f" ({x['ungraded']} ungraded)" if x["ungraded"] else "")),
                     ("Invented prices (target 0)", lambda x: str(x["invented_prices"])),
                     ("Mean prompt tokens", lambda x: str(x["mean_prompt_tokens"])),
                     ("Mean latency (s)", lambda x: str(x["mean_latency_s"]))):
        rows.append([label, cell("rag", f), cell("full", f)])
    orders = [["Orders", "Result"],
              ["Exact tickets", f"{o['exact']}/{o['total']}" if o else "PENDING"],
              ["Exact, with a modification", o["with_modification"] if o else "PENDING"],
              ["Expected refusals made", o["refusals_made"] if o else "PENDING"],
              ["By language", ", ".join(f"{k} {v}" for k, v in o["by_language"].items()) if o else "PENDING"]]
    return rows, orders


# Handles verdict text.
def verdict_text(res):
    qa = (res or {}).get("summary", {}).get("qa", {})
    if len(qa) < 2:
        return "PENDING: run python scripts/evaluate.py, grade the answers, then rebuild this report."
    a, b = qa["rag"], qa["full"]
    if a["ungraded"] or b["ungraded"]:
        return f"Not decided: {a['ungraded'] + b['ungraded']} answers still need grading (results/manual_grades.csv)."
    ka, kb = (a["correct"], -a["invented_prices"]), (b["correct"], -b["invented_prices"])
    head = "Tie on accuracy and invented prices" if ka == kb else \
        ("RAG wins" if ka > kb else "Pasting the full menu wins") + " on accuracy (ties broken by invented prices)"
    return (f"{head}: RAG {a['correct']}/15 with {a['invented_prices']} invented price(s), full menu {b['correct']}/15 with "
            f"{b['invented_prices']}. Prompt tokens {a['mean_prompt_tokens']} vs {b['mean_prompt_tokens']}, "
            f"latency {a['mean_latency_s']}s vs {b['mean_latency_s']}s.")


# -> (list of 3 (title, what, cause), note)
def failures(res):
    """-> (list of 3 (title, what, cause), note)"""
    if not res:
        return [("Failure " + str(i), "PENDING", "PENDING") for i in (1, 2, 3)], "Filled after the evaluation run."
    chosen = OUT / "failures_selected.json"
    if chosen.exists():
        items = json.loads(chosen.read_text(encoding="utf-8"))[:3]
        return [(f"{f['id']} [{f['mode']}]", f["what"], f["cause"]) for f in items], "Selected and checked by the team."
    found = [(f"{r['id']} [orders, {r['lang']}]", "Final ticket differs in: " + ", ".join(r["differences"]), evaluate.order_cause(r))
             for r in res["orders"] if not r["exact"]]
    for mode, rows in res["qa"].items():
        found += [(f"{r['id']} [{mode}, {r['lang']}]", "Answered: " + r["answer"][:160], evaluate.cause_of(r))
                  for r in rows if ev.verdict(r, res["_manual"])[0] is False]
    note = "AUTO-SELECTED (first in file order) with suggested causes: verify, then write results/failures_selected.json."
    if len(found) < 3:
        note += f" Only {len(found)} failure(s) found."
    return found[:3], note


# Handles latin.
def latin(text):
    return re.sub(r"[؀-ۿ][؀-ۿ\s،؟]*", "[Arabic] ", str(text)).replace("✅", "").replace("❌", "")


# Handles meta line.
def meta_line(res):
    if not res:
        return "No evaluation run yet."
    m = res["meta"]
    graded = ", ".join(f"{k}: {v['graded_by']}" for k, v in res["summary"]["qa"].items())
    return f"Run {m['date']}, model {m['model']} ({m['backend']}), embeddings {m['embedder']}, top-k {m['top_k']}. Graded by {graded or 'n/a'}."


# Handles choices.
def choices(res):
    m = res["meta"] if res else {"model": "qwen2.5:7b (default)", "embedder": "bge-m3 (default)"}
    fill = dict(model=m["model"], embedder=m["embedder"], chunks=len(build_chunks()))
    return [(a.format(**fill), b.format(**fill)) for a, b in CHOICES]


# Handles pdf.
def pdf(res):
    from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    ss = getSampleStyleSheet()
    for n in ("BodyText", "Bullet"):
        ss[n].fontSize, ss[n].leading = 8.8, 11
    ss["Heading2"].fontSize, ss["Heading2"].spaceBefore, ss["Heading2"].spaceAfter = 11.5, 6, 3
    p = lambda t, st="BodyText": Paragraph(escape(latin(t)), ss[st])

    d = Drawing(500, 150)

    # Handles box.
    def box(x, y, w, label, sub, fill):
        d.add(Rect(x, y, w, 34, rx=5, ry=5, fillColor=colors.HexColor(fill), strokeColor=colors.HexColor("#555555")))
        d.add(String(x + w / 2, y + 20, label, textAnchor="middle", fontSize=8.5, fontName="Helvetica-Bold"))
        d.add(String(x + w / 2, y + 8, sub, textAnchor="middle", fontSize=7))

    # Handles arrow.
    def arrow(x1, y1, x2, y2):
        import math
        d.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#333333")))
        a = math.atan2(y2 - y1, x2 - x1)
        d.add(Polygon([x2, y2, x2 - 6 * math.cos(a - .4), y2 - 6 * math.sin(a - .4), x2 - 6 * math.cos(a + .4),
                       y2 - 6 * math.sin(a + .4)], fillColor=colors.HexColor("#333333"), strokeWidth=0))

    box(0, 96, 80, "Customer", "Gradio chat", "#eeeeee")
    box(110, 96, 105, "LLM parser", "message -> JSON actions", "#ffe8c2")
    box(250, 96, 110, "Guards + bot", "explicit yes, real phone", "#d9ecff")
    box(390, 96, 110, "Order engine", "menu, state, totals", "#d9ecff")
    box(0, 10, 80, "Reply", "templates / answer", "#eeeeee")
    box(110, 10, 105, "LLM answer", "from context only", "#ffe8c2")
    box(250, 10, 110, "Context", "RAG top-k  or  full menu", "#e3f4dc")
    box(390, 10, 110, "3 menus (JSON)", "items, FAQ, delivery", "#e3f4dc")
    arrow(80, 113, 110, 113); arrow(215, 113, 250, 113); arrow(360, 113, 390, 113)
    arrow(280, 96, 190, 44); arrow(250, 27, 215, 27); arrow(390, 27, 360, 27); arrow(445, 44, 445, 96); arrow(110, 27, 80, 27)
    d.add(String(222, 74, "question", fontSize=7))

    # Handles table.
    def table(rows, widths):
        t = Table([[p(c) for c in r] for r in rows], colWidths=widths)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee"))]))
        return t

    W = A4[0] - 30 * mm
    qa_rows, order_rows = results_rows(res)
    fails, note = failures(res)
    story = [p("PizzaBot Batna: results sheet", "Title"), p(PROBLEM), p("Architecture", "Heading2"), d,
             p("Technical choices", "Heading2"), table([["Choice", "Why"]] + [list(c) for c in choices(res)], [W * .28, W * .72]),
             p("Results", "Heading2"), p(meta_line(res)), table(qa_rows, [W * .34, W * .33, W * .33]), Spacer(1, 5),
             table(order_rows, [W * .34, W * .66]), p("RAG vs. pasting", "Heading2"), p(verdict_text(res)),
             p("Three failures", "Heading2"), p(note),
             table([["Case", "What happened", "Cause"]] + [[a, b[:220], c[:260]] for a, b, c in fails], [W * .18, W * .38, W * .44]),
             p("Limits", "Heading2")] + [Paragraph(escape(x), ss["Bullet"], bulletText="•") for x in LIMITS]
    pages = []
    SimpleDocTemplate(str(DOCS / "results_sheet.pdf"), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                      topMargin=10 * mm, bottomMargin=10 * mm, title="PizzaBot results sheet").build(
        story, onFirstPage=lambda c, doc: pages.append(1), onLaterPages=lambda c, doc: pages.append(1))
    return len(pages)


# Handles slides.
def slides(res):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    P = Presentation()
    P.slide_width, P.slide_height = Inches(13.333), Inches(7.5)
    dark, accent = RGBColor(0x22, 0x22, 0x22), RGBColor(0xC0, 0x39, 0x2B)

    # Handles slide.
    def slide(title, notes):
        s = P.slides.add_slide(P.slide_layouts[5])
        h = s.shapes.title
        h.left, h.top, h.width, h.height = Inches(.6), Inches(.3), Inches(12.1), Inches(.9)
        h.text = title
        h.text_frame.paragraphs[0].font.size, h.text_frame.paragraphs[0].font.color.rgb = Pt(34), accent
        s.notes_slide.notes_text_frame.text = notes
        return s

    # Handles text.
    def text(s, items, top=1.5, height=5.5, size=20):
        tf = s.shapes.add_textbox(Inches(.7), Inches(top), Inches(11.9), Inches(height)).text_frame
        tf.word_wrap = True
        for i, item in enumerate(items):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.text, para.space_after = item, Pt(10)
            para.font.size, para.font.color.rgb = Pt(size), dark

    # Handles table.
    def table(s, rows, top, widths, size=16):
        t = s.shapes.add_table(len(rows), len(rows[0]), Inches(.7), Inches(top), Inches(sum(widths)),
                               Inches(.45 * len(rows))).table
        for j, w in enumerate(widths):
            t.columns[j].width = Inches(w)
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                t.cell(i, j).text = str(value)
                t.cell(i, j).text_frame.paragraphs[0].font.size = Pt(size)

    qa_rows, order_rows = results_rows(res)
    s = slide("PizzaBot Batna: the problem", "Say who the user is and the two hard rules.")
    text(s, [PROBLEM, f"{len(load_restaurants())} restaurants · text chat · delivery orders", "Hard rules: no invented price, no confirmation without a yes, refuse what is not on the menu."], size=24)

    s = slide("Architecture", "Follow one order message, then one question.")
    flow = [("Order", ["Message", "LLM → JSON actions", "Guards", "Order engine", "Template reply"]),
            ("Question", ["Question", "Top-k chunks or full menu", "LLM answers from context", "Reply"])]
    for row, (label, steps) in enumerate(flow):
        y = 2.0 + row * 2.4
        text(s, [label], top=y - .55, height=.4, size=18)
        w = 12.0 / len(steps)
        for i, step in enumerate(steps):
            b = s.shapes.add_shape(MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, Inches(.65 + i * w), Inches(y), Inches(w), Inches(1.2))
            b.text_frame.word_wrap, b.text = True, step
            b.text_frame.paragraphs[0].font.size = Pt(14)
            b.fill.solid()
            b.fill.fore_color.rgb = RGBColor(0xC0, 0x39, 0x2B) if "LLM" in step else RGBColor(0x34, 0x49, 0x5E)
            b.line.fill.background()

    s = slide("Design choices", "Insist on: the model never does arithmetic.")
    table(s, [["Choice", "Why"]] + [list(c) for c in choices(res)], 1.5, [3.4, 8.5], 14)

    s = slide("Results", meta_line(res))
    table(s, order_rows, 1.5, [4.5, 7.4], 18)
    table(s, qa_rows, 4.2, [4.5, 3.7, 3.7], 16)

    s = slide("RAG vs. pasting the menu", "Same model, same instructions, same information. Only the context differs.")
    table(s, qa_rows, 1.5, [4.5, 3.7, 3.7], 18)
    text(s, [verdict_text(res)], top=4.4, height=2.5, size=22)

    fails, note = failures(res)
    s = slide("Three failures", note)
    table(s, [["Case", "What happened", "Cause"]] + [[a, b[:150], c[:170]] for a, b, c in fails], 1.5, [2.3, 4.6, 5.0], 13)
    if "AUTO" in note:
        text(s, [note], top=6.6, height=.6, size=12)

    s = slide("Limits", "Be the first to say these.")
    text(s, LIMITS, size=19)
    s = slide("Conclusion", "Then switch to the live demo.")
    text(s, ["Python owns the rules and the money; the model only reads the customer and phrases menu answers.",
             verdict_text(res), "Next: more test cases, real menus, a second model, human-written test conversations.", "Live demo →"], size=22)
    P.save(DOCS / "slides.pptx")
    return len(P.slides)


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    results = load()
    n_pages, n_slides = pdf(results), slides(results)
    print(f"docs/results_sheet.pdf: {n_pages} page(s) · docs/slides.pptx: {n_slides} slides · results: {'yes' if results else 'PENDING'}")
    if n_pages > 2 or n_slides > 8:
        raise SystemExit("Over the limit (2 pages / 8 slides): shorten the text.")
