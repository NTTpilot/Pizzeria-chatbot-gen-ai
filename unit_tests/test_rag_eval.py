"""Corpus, retrieval plumbing, scoring rules, HTTP clients, and the frozen test set."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from oracle import ScriptedLLM

from pizzabot import evaluation as ev
from pizzabot.corpus import build_chunks
from pizzabot.data import load_restaurants
from pizzabot.embeddings import LexicalEmbedder, OllamaEmbedder
from pizzabot.llm import LLMError, OllamaClient, OpenAICompatClient, make_llm
from pizzabot.prices import extract_prices, invented_prices
from pizzabot.qa import answer_question
from pizzabot.rag import Retriever

ROOT = Path(__file__).resolve().parents[1]


# Verifies test set is frozen.
def test_test_set_is_frozen():
    for line in (ROOT / "tests" / "FROZEN.sha256").read_text().split("\n"):
        if line:
            digest, name = line.split()
            assert ev.file_hash(ROOT / "tests" / name) == digest, f"{name} changed after it was frozen"


# Verifies one chunk per item supplement list and faq.
def test_one_chunk_per_item_supplement_list_and_faq():
    chunks = build_chunks()
    assert len(chunks) == sum(len(r["menu"]) + 1 + len(r["faq"]) for r in load_restaurants().values())
    assert len({c.id for c in chunks}) == len(chunks)


# Verifies retrieval and both qa paths.
def test_retrieval_and_both_qa_paths():
    r = Retriever(LexicalEmbedder(), top_k=5)
    assert "r3_burger" in [c.id for c, _ in r.search("pizza Burger Pizza Chélia prix")]
    llm = ScriptedLLM(["a", "b"])
    rag = answer_question("prix burger ?", llm, "rag", r)
    full = answer_question("prix burger ?", llm, "full")
    assert len(rag.chunk_ids) == 5 and len(full.chunk_ids) == len(build_chunks())
    assert llm.calls[0][0] == llm.calls[1][0]


# Verifies price extraction.
@pytest.mark.parametrize("text,expected", [
    ("La L coûte 1 800 DA.", [1800]), ("S 300, M 450 et L 600 DA", [300, 450, 600]), ("300/450/600 DA", [300, 450, 600]),
    ("السعر ١٨٠٠ دج", [1800]), ("ouvert 10:00, pizza 40 cm, tel 0550123456", []), ("DA 150", [150]), ("2.000 DA", [2000]),
    ("S : 300 / M : 450 / L : 600 DA", [300, 450, 600]), ("pour 2, 900 DA", [900]),
])
def test_price_extraction(text, expected):
    assert extract_prices(text) == expected


# Verifies invented prices.
def test_invented_prices():
    assert invented_prices("Les tacos coûtent 475 DA, la livraison 0 DA, la Royale 1800 DA") == [475]


# Verifies auto check.
def test_auto_check():
    q = {q["id"]: q for q in ev.load_tests("questions.json")}
    assert ev.auto_check(q["q09"], "1 800 DA") is True
    assert ev.auto_check(q["q09"], "18000 DA") is False
    assert ev.auto_check(q["q05"], "oui") is None
    assert ev.auto_check(q["q11"], "Non, pas de tacos au menu.") is True
    assert ev.auto_check(q["q11"], "Oui, 500 DA") is False


# Verifies manual grade beats judge beats auto.
def test_manual_grade_beats_judge_beats_auto():
    row = dict(mode="rag", id="q01", answer_key="k", auto=True, judge={"correct": False})
    assert ev.verdict(row, {}) == (False, "judge")
    assert ev.verdict(row, {("rag", "q01", "k"): True}) == (True, "manual")


class FakeServer(BaseHTTPRequestHandler):
    seen = []

    # Handles do POST.
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeServer.seen.append((self.path, body))
        if self.path == "/api/chat":
            out = {"message": {"content": "salut"}, "prompt_eval_count": 7, "eval_count": 2}
        elif self.path == "/api/embed":
            out = {"embeddings": [[3.0, 4.0] for _ in body["input"]]}
        else:
            out = {"choices": [{"message": {"content": "salut"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 2}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    # Writes or exports message.
    def log_message(self, *a):
        pass


# Verifies http clients against a fake server.
def test_http_clients_against_a_fake_server(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        for client in (OllamaClient("m", url), OpenAICompatClient("m", url + "/v1", "k")):
            r = client.chat([{"role": "user", "content": "x"}], json_mode=True)
            assert (r.text, r.prompt_tokens, r.completion_tokens) == ("salut", 7, 2)
        assert FakeServer.seen[0][1]["options"]["num_ctx"] >= 16384
        vectors = OllamaEmbedder(host=url).passages(["a"] * 40)
        assert vectors.shape == (40, 2) and abs(float(vectors[0] @ vectors[0]) - 1) < 1e-6
    finally:
        server.shutdown()


# Verifies current restaurant hint is dropped when the question names one.
def test_current_restaurant_hint_is_dropped_when_the_question_names_one():
    llm = ScriptedLLM(["a", "b"])
    answer_question("horaires ?", llm, "full", restaurant="r1")
    answer_question("horaires du Four d'Or ?", llm, "full", restaurant="r1")
    assert "Le client commande" in llm.calls[0][1]["content"] and "Le client commande" not in llm.calls[1][1]["content"]


# Verifies unknown backend.
def test_unknown_backend():
    with pytest.raises(LLMError):
        make_llm(backend="nope")
