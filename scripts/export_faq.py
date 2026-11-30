"""Writes the human-readable FAQ + delivery text file of each restaurant (data/<id>_faq.txt) from the JSON."""
from _common import ROOT

from pizzabot.data import load_restaurants

for rid, r in sorted(load_restaurants().items()):
    d = r["delivery"]
    lines = [f"{r['name']} — {r['address']}", f"Horaires : {r['hours']['days']}, {r['hours']['open']} - {r['hours']['close']}",
             f"Livraison : {d['zone']} · {d['fee']} DA · minimum {d['min_order']} DA · " +
             (f"gratuite dès {d['free_above']} DA" if d["free_above"] else "pas de seuil de gratuité"),
             "Promotions : " + " ".join(p["description"] for p in r["promotions"]),
             "Paiement : " + ", ".join(r["payment"]), "", "FAQ"]
    lines += [f"Q : {f['q']}\nR : {f['a']}" for f in r["faq"]]
    (ROOT / "data" / f"{rid}_faq.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("ok")
