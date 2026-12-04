"""Chat demo: python app.py  (then open the printed link; --share gives a public link, e.g. on Colab)."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import gradio as gr

from pizzabot.bot import Bot
from pizzabot.data import load_restaurants
from pizzabot.embeddings import make_embedder
from pizzabot.llm import LLMError, make_llm
from pizzabot.pricing import DAYS
from pizzabot.rag import Retriever


# Creates or computes ui.
def build_ui(llm, retriever):
    names = [(r["name"], rid) for rid, r in sorted(load_restaurants().items())]

    # Handles new bot.
    def new_bot(rid, day, mode):
        return Bot(llm, retriever, restaurant=rid or None, day=day, qa_mode=mode)

    # Handles panel.
    def panel(bot):
        snap = bot.session.snapshot()
        p = snap["pricing"]
        total = (f"### Total : {p['total']} DA\nSous-total {p['subtotal']} · remise {p['discount']} · "
                 f"livraison {p['delivery_fee']}") if p else "### Total : —"
        return f"**Statut : {snap['status']}**\n\n{total}", snap

    # Handles send.
    def send(message, history, bot, rid, day, mode):
        bot = bot or new_bot(rid, day, mode)
        if not (message or "").strip():
            return "", history, bot, *panel(bot), rid
        bot.qa_mode = mode
        try:
            reply = bot.handle(message).reply
        except LLMError as e:
            reply = f"⚠️ Modèle injoignable : {e}"
        history = history + [{"role": "user", "content": message},
                             {"role": "assistant", "content": reply.replace("\n", "  \n")}]
        return "", history, bot, *panel(bot), bot.session.order.restaurant

    # Handles reset.
    def reset(rid, day, mode):
        bot = new_bot(rid, day, mode)
        return [], bot, *panel(bot)

    with gr.Blocks(title="PizzaBot Batna") as demo:
        gr.Markdown("# 🍕 PizzaBot Batna\nRestaurants fictifs · français, arabizi, العربية")
        state = gr.State(None)
        with gr.Row():
            with gr.Column(scale=3):
                chat = gr.Chatbot(height=480, label="Conversation")
                box = gr.Textbox(label="Votre message", placeholder="ex : nheb pizza Reine L")
                clear = gr.Button("Nouvelle commande")
            with gr.Column(scale=2):
                resto = gr.Dropdown(names, value="r1", label="Restaurant")
                day = gr.Dropdown(list(DAYS), value="samedi", label="Jour de la commande")
                mode = gr.Radio(["rag", "full"], value="rag", label="Questions sur le menu")
                summary = gr.Markdown("**Statut : COLLECTING**\n\n### Total : —")
                basket = gr.JSON(label="Panier (état Python)")
        box.submit(send, [box, chat, state, resto, day, mode], [box, chat, state, summary, basket, resto])
        for trigger in (clear.click, resto.input, day.input):
            trigger(reset, [resto, day, mode], [chat, state, summary, basket])
    return demo


# Runs the main program entry point.
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model")
    ap.add_argument("--embed-backend", choices=["ollama", "st", "lexical"])
    ap.add_argument("--share", action="store_true")
    ap.add_argument("--port", type=int, default=7860)
    args = ap.parse_args()
    try:
        llm = make_llm(args.model)
        llm.chat([{"role": "user", "content": "ping"}], max_tokens=1)
        retriever = Retriever(make_embedder(args.embed_backend))
    except LLMError as e:
        raise SystemExit(f"Cannot start: {e}\nSee README.md (is Ollama running and are the models pulled?)")
    build_ui(llm, retriever).launch(share=args.share, server_port=args.port)


if __name__ == "__main__":
    main()
