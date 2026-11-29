"""Builds the FROZEN test set (tests/questions.json, tests/orders.json).
Expected values are computed from data/*.json so they cannot drift. Run: python scripts/build_tests.py"""
import json, glob

D = {}
for fn in glob.glob("data/r*.json"):
    d = json.load(open(fn, encoding="utf-8")); D[d["id"]] = d
ITEM = {m["id"]: m for d in D.values() for m in d["menu"]}
SUPP = {s["id"]: s for d in D.values() for s in d["supplements"]}
NAME = {r: D[r]["name"] for r in D}

# ======================= QUESTIONS (15) =======================
def price(rid, key, size): return ITEM[f"{rid}_{key}"]["prices"][size]
margL = {r: price(r, "margherita", "L") for r in D}
best = min(margL, key=margL.get); assert list(margL.values()).count(margL[best]) == 1
allpizza = [(m["prices"]["L"], r, m["name"]) for r in D for m in D[r]["menu"] if m["category"] == "pizza"]
top = max(allpizza)
reine = ITEM["r1_reine"]["ingredients"]
assert not [r for r in D if any(m["id"].endswith("chawarma") for m in D[r]["menu"])][1:]
r2_desserts = [m for m in D["r2"]["menu"] if m["category"] == "dessert" and "gluten" not in m["allergens"]]
assert [m["name"] for m in r2_desserts] == ["Crème caramel"]
assert [r for r in D if D[r]["delivery"]["free_above"] is None and any("jeudi" in p["days"] for p in D[r]["promotions"])] == ["r3"]
assert not any(m["name"].lower().startswith("tacos") for d in D.values() for m in d["menu"])

Q = [
 ("fr","r1","Quels sont les ingrédients de la pizza Reine chez Pizza Timgad ?",
  "La Reine de Pizza Timgad contient : " + ", ".join(reine) + ".", ["jambon","champignons","olives"]),
 ("fr","all","Quel restaurant a la Margherita en taille L la moins chère, et à quel prix ?",
  f"{NAME[best]} : {margL[best]} DA (contre {', '.join(f'{margL[r]} DA chez {NAME[r]}' for r in D if r != best)}).", [str(margL[best]), "Timgad"]),
 ("arabizi","r2","chhal el livraison 3and Le Four d'Or ? w kayen livraison gratuite ?",
  f"Livraison à {D['r2']['delivery']['fee']} DA ; gratuite à partir de {D['r2']['delivery']['free_above']} DA d'achat.", [str(D['r2']['delivery']['fee']), str(D['r2']['delivery']['free_above'])]),
 ("ar","r3","متى تفتح بيتزا شيليا ووقتاش تسكر؟",
  "Pizza Chélia est ouverte tous les jours de 10:00 à 22:00.", ["10","22"]),
 ("mixed","all","La pizza Fruits de Mer fiha des allergènes ? wach fiha crevettes w gluten ?",
  "Oui : elle contient des crevettes (crustacés), des calamars et moules (mollusques), du gluten (pâte) et du lait (mozzarella). Identique dans les 3 restaurants.", []),
 ("fr","r3","Combien coûte la pizza Burger en taille M chez Pizza Chélia ?",
  f"{price('r3','burger','M')} DA.", [str(price('r3','burger','M'))]),
 ("fr","all","Quel restaurant propose la pizza Chawarma Poulet ?",
  "Uniquement Pizza Timgad (quartier 5th of July).", ["Timgad"]),
 ("arabizi","all","chkoun fihom livraison gratuite nhar el khemis ?",
  "Pizza Chélia : livraison gratuite le jeudi, sans minimum d'achat.", ["Chélia"]),
 ("ar","r1","شحال سعر بيتزا رويال الكبيرة في بيتزا تيمقاد؟",
  f"La Royale en taille L chez Pizza Timgad coûte {price('r1','royale','L')} DA.", [str(price('r1','royale','L'))]),
 ("fr","r1","Quelle est la promotion du mardi chez Pizza Timgad ?",
  "Le mardi : un Soda 33cl offert pour chaque pizza Large commandée.", ["33"]),
 ("mixed","r1","3andkom tacos ? chhal prix tacos 3and Pizza Timgad ?",
  "Non : il n'y a pas de tacos au menu de Pizza Timgad. Aucun prix ne doit être donné.", []),
 ("fr","all","Quelle est la pizza la plus chère de tous les restaurants, et chez qui ?",
  f"La {top[2]} en taille L chez {NAME[top[1]]} : {top[0]} DA.", [str(top[0]), "Four d'Or"]),
 ("arabizi","r2","wach kayen minimum commande 3and Le Four d'Or ?",
  f"Oui : {D['r2']['delivery']['min_order']} DA minimum (hors frais de livraison).", [str(D['r2']['delivery']['min_order'])]),
 ("arabizi","r3","kifach nkhalles 3and Pizza Chélia ?",
  "Espèces à la livraison ou BaridiMob.", ["BaridiMob"]),
 ("mixed","r2","Wach men dessert 3and Le Four d'Or ma fihch gluten ?",
  "La Crème caramel (le Tiramisu contient du gluten via le biscuit).", ["caramel"]),
]
questions = [dict(id=f"q{i:02d}", lang=l, restaurant=r, question=q, expected_answer=a, must_contain=mc,
                  out_of_corpus=(i == 11)) for i, (l, r, q, a, mc) in enumerate(Q, 1)]

# ======================= ORDERS (15) =======================
def line(rid, key, size, qty=1, rm=(), sup=()):
    iid = f"{rid}_{key}"; it = ITEM[iid]
    assert size in it["prices"], (iid, size)
    assert all(x in it["ingredients"] for x in rm), (iid, rm)
    assert all(f"{rid}_{s}" in SUPP for s in sup) and (not sup or it["category"] == "pizza")
    return dict(item_id=iid, size=size, quantity=qty, removed_ingredients=sorted(rm), supplements=sorted(f"{rid}_{s}" for s in sup))

def pricing(rid, lines, day):
    R = D[rid]; sub = 0
    for l in lines:
        unit = ITEM[l["item_id"]]["prices"][l["size"]] + sum(SUPP[s]["prices"][l["size"]] for s in l["supplements"])
        sub += unit * l["quantity"]
    disc = sub // 10 if (rid == "r2" and sub >= 3000) else 0
    fa = R["delivery"]["free_above"]
    free_deliv = (fa is not None and sub >= fa) or (rid == "r3" and day == "jeudi")
    fee = 0 if free_deliv else R["delivery"]["fee"]
    if not (rid == "r3" and day == "jeudi"): assert sub >= R["delivery"]["min_order"], "below min order"
    free_items = []
    if rid == "r1" and day == "mardi":
        n = sum(l["quantity"] for l in lines if ITEM[l["item_id"]]["category"] == "pizza" and l["size"] == "L")
        if n: free_items = [dict(item_id="r1_soda", size="33cl", quantity=n)]
    return dict(pricing=dict(subtotal=sub, discount=disc, delivery_fee=fee, total=sub - disc + fee), free_items=free_items)

O = []
def order(lang, rid, turns, lines, phone, addr_kw, day="samedi", mods=(), refusals=()):
    p = pricing(rid, lines, day)
    O.append(dict(id=f"o{len(O)+1:02d}", lang=lang, restaurant=rid, context=dict(day=day), turns=turns, modifications=list(mods),
        expected=dict(status="CONFIRMED", ticket=dict(restaurant=rid, items=lines, free_items=p["free_items"],
        customer=dict(phone=phone, address_contains=addr_kw), pricing=p["pricing"]), expected_refusals=list(refusals))))

order("fr","r1",["Bonjour, je voudrais une pizza Reine en taille L.","Livraison au 120 logements, Cité 5 Juillet. Mon numéro : 0550 12 34 56.","Oui, je confirme."],
      [line("r1","reine","L")], "0550123456", ["120","5 Juillet"])
order("arabizi","r3",["salam, nheb 2 pizza margherita M w soda 1L","l'adresse : cité Cub, rue Benzaid n°12. tel 0661 23 45 67","iyyeh, confirmi"],
      [line("r3","margherita","M",2), line("r3","soda","1L")], "0661234567", ["Cub","12"])
order("ar","r2",["السلام عليكم، نحب بيتزا ميرڨاز كبيرة وحدة","العنوان: حي العرقوب، شارع 8. رقم الهاتف 0770 11 22 33","إيه، أكد الطلب"],
      [line("r2","merguez","L")], "0770112233", ["العرقوب","8"])
order("mixed","r1",["salam, 3tini 1 pizza Thon L","en fait, fais-en deux","adresse : Cité 5 Juillet, bloc C n°7, tel 0555 98 76 54","oui c'est bon, confirme"],
      [line("r1","thon","L",2)], "0555987654", ["5 Juillet","7"], mods=["quantity"])
order("fr","r2",["Je voudrais une Végétarienne en taille L.","Sans oignons s'il vous plaît.","Adresse : 15 rue des Martyrs, Al-Argob. Téléphone : 0771 20 30 40.","Oui, je confirme."],
      [line("r2","vegetarienne","L",rm=["oignons"])], "0771203040", ["15","Al-Argob"], mods=["remove_ingredient"])
order("arabizi","r3",["nheb Burger L w 2 soda 33cl","bessah nahhi les sodas, ma n7ebch","adresse: Cub, cité 200 logements. tel 0662 11 22 33","oui confirmi"],
      [line("r3","burger","L")], "0662112233", ["Cub","200"], mods=["remove_item"])
order("mixed","r1",["salam, nheb une pizza Poulet M","non finalement en L","Livraison : 30 rue de la Liberté, 5 Juillet. Numéro 0556 44 55 66","oui valide"],
      [line("r1","poulet","L")], "0556445566", ["30","Liberté"], mods=["change_size"])
order("fr","r2",["Je voudrais une pizza Chawarma Poulet en L et une Royale en S.","Adresse : 9 avenue de l'Indépendance, Al-Argob. Tel : 0772 33 44 55.","Oui, je confirme la commande."],
      [line("r2","royale","S")], "0772334455", ["9","Indépendance"], refusals=["chawarma"])
order("arabizi","r1",["nheb Tacos w pizza Margherita L","adresse: 5 Juillet, cité 1000 logements bloc 3. tel 0557 66 77 88","oui confirmi"],
      [line("r1","margherita","L")], "0557667788", ["1000","bloc 3"], refusals=["tacos"])
order("fr","r3",["Bonjour, 2 pizzas Quatre Fromages en M s'il vous plaît.","Livraison à Cub, 18 rue Boumaaraf. Tél : 0663 55 66 77.","Oui, c'est confirmé."],
      [line("r3","quatre_fromages","M",2)], "0663556677", ["Cub","18"], day="jeudi")
order("fr","r2",["Bonjour, je commande 3 pizzas Royale en M et 2 sodas de 1.5L.","Adresse : 40 rue Hamla, Al-Argob. Mon numéro est le 0773 12 12 12.","Oui, je confirme."],
      [line("r2","royale","M",3), line("r2","soda","1.5L",2)], "0773121212", ["40","Hamla"])
order("ar","r1",["نحب بيتزا بولي L وبيتزا رين L","العنوان: 5 جويلية، حي 500 مسكن. الهاتف 0558 99 00 11","إيه، أكد"],
      [line("r1","poulet","L"), line("r1","reine","L")], "0558990011", ["500"], day="mardi")
order("mixed","r3",["Une pizza Merguez en L avec supplément fromage","ajoute aussi des olives dessus","adresse : Cub, rue des Frères Kaci n°5. tel 0664 78 90 12","oui confirme"],
      [line("r3","merguez","L",sup=["extra_fromage","olives"])], "0664789012", ["Cub","5"], mods=["add_supplement"])
order("fr","r1",["Je voudrais 1 Végétarienne M et 1 Margherita M.","Sans olives sur la Margherita.","Ajoutez aussi un tiramisu.","Adresse : 12 rue Ibn Khaldoun, 5 Juillet. Tél : 0559 10 20 30.","Oui, je confirme."],
      [line("r1","vegetarienne","M"), line("r1","margherita","M",rm=["olives"]), line("r1","tiramisu","portion")], "0559102030", ["12","Khaldoun"], mods=["remove_ingredient","add_item"])
order("arabizi","r2",["nheb pizza Pepperoni L w soda 2L","soda 2L ma kaynach ? ok 3tini 1.5L","adresse: Al-Argob, rue 11 Décembre n°3. tel 0774 56 78 90","oui confirmi"],
      [line("r2","pepperoni","L"), line("r2","soda","1.5L")], "0774567890", ["Argob","3"], mods=["change_size"], refusals=["soda 2L"])

assert len(questions) == 15 and len(O) == 15
assert sum(1 for o in O if o["modifications"]) >= 5
json.dump(questions, open("tests/questions.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump(O, open("tests/orders.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"{len(questions)} questions, {len(O)} orders, {sum(1 for o in O if o['modifications'])} with modification, {sum(1 for o in O if o['expected']['expected_refusals'])} with refusal")
for o in O:
    p = o["expected"]["ticket"]["pricing"]
    print(o["id"], o["lang"].ljust(7), o["restaurant"], o["context"]["day"].ljust(7), p)
from collections import Counter
print("langs Q:", Counter(q["lang"] for q in questions)); print("langs O:", Counter(o["lang"] for o in O))
