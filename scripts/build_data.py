"""Builds the 3-restaurant corpus (data/*.json). Run: python scripts/build_data.py
Data is FICTIONAL (drafted with AI assistance, checked by hand - declare in README)."""
import json, os, re, re

def r50(x): return int(x / 50 + 0.5) * 50
def r10(x): return int(x / 10 + 0.5) * 10

# ---------- allergen derivation from ingredients ----------
ALLERGEN_KEYWORDS = {
    "milk": ["mozzarella", "emmental", "chèvre", "bleu", "crème", "cheddar", "mascarpone", "beurre", "lait"],
    "fish": ["thon", "anchois"],
    "crustaceans": ["crevettes"],
    "molluscs": ["calamars", "moules"],
    "eggs": ["oeuf", "sauce burger", "mayonnaise", "tiramisu", "brownie", "crème caramel"],
    "gluten": ["pâte", "pané", "makroud", "pain", "semoule", "biscuit", "farine"],
    "nuts": ["noix", "amandes"],
}
def allergens(ings, dough=True):
    out = set(["gluten"]) if dough else set()
    for a, kws in ALLERGEN_KEYWORDS.items():
        if any(re.search(r"\b" + re.escape(k), i) for i in ings for k in kws):  # word-start match: "boeuf" must not match "oeuf"
            out.add(a)
    return sorted(out)

# ---------- pizza catalogue (base prices S/M/L in DA, before restaurant factor) ----------
SHARED = [
 ("margherita", "Margherita", ["sauce tomate","mozzarella","origan","olives"], (300,450,600)),
 ("vegetarienne", "Végétarienne", ["sauce tomate","mozzarella","poivrons","champignons","oignons","olives","maïs"], (400,550,750)),
 ("thon", "Thon", ["sauce tomate","mozzarella","thon","oignons","olives"], (450,650,850)),
 ("reine", "Reine", ["sauce tomate","mozzarella","jambon de dinde","champignons","olives"], (450,650,900)),
 ("merguez", "Merguez", ["sauce tomate","mozzarella","merguez","poivrons","oignons","harissa"], (450,650,900)),
 ("poulet", "Poulet", ["sauce tomate","mozzarella","poulet","champignons","crème fraîche"], (500,700,950)),
 ("pepperoni", "Pepperoni", ["sauce tomate","mozzarella","pepperoni de boeuf","olives"], (550,750,1000)),
 ("quatre_fromages", "Quatre Fromages", ["crème fraîche","mozzarella","emmental","chèvre","bleu"], (600,850,1100)),
 ("barbecue", "Poulet Barbecue", ["sauce barbecue","mozzarella","poulet","oignons","poivrons"], (600,850,1100)),
 ("fruits_de_mer", "Fruits de Mer", ["sauce tomate","mozzarella","crevettes","calamars","moules","ail","persil"], (700,1000,1300)),
 ("royale", "Royale", ["sauce tomate","mozzarella","emmental","viande hachée","poulet","merguez","champignons","poivrons","olives","oeuf"], (1000,1400,1800)),
]
UNIQUE = {
 "r1": [("chakchouka","Chakchouka",["sauce tomate","mozzarella","poivrons","oignons","oeuf","harissa"],(400,550,750)),
        ("chawarma","Chawarma Poulet",["sauce blanche","mozzarella","chawarma de poulet","oignons","cornichons","frites"],(550,800,1050))],
 "r2": [("cordon_bleu","Cordon Bleu",["crème fraîche","mozzarella","escalope de poulet panée","jambon de dinde","emmental"],(550,800,1050)),
        ("kefta","Kefta",["sauce tomate","mozzarella","kefta","oignons","poivrons","persil"],(500,750,1000))],
 "r3": [("napolitaine","Napolitaine",["sauce tomate","mozzarella","anchois","câpres","olives"],(350,500,700)),
        ("burger","Burger",["sauce burger","mozzarella","steak haché","cheddar","oignons","cornichons"],(600,850,1100))],
}

# ---------- non-pizza items: (key, name, category, ingredients, {size: (r1,r2,r3)}) ----------
DRINKS = [
 ("soda","Soda (Coca-Cola, Fanta ou Sprite)",{"33cl":(100,120,100),"1L":(200,220,200),"1.5L":(250,280,250)}),
 ("selecto","Hamoud Boualem Selecto",{"33cl":(100,120,100),"1L":(180,200,180)}),
 ("eau","Eau minérale",{"50cl":(50,50,50),"1.5L":(80,100,80)}),
 ("jus","Jus de fruits Rouiba",{"25cl":(100,120,100),"1L":(250,280,250)}),
]
DESSERTS = {
 "r1":[("tiramisu","Tiramisu",["mascarpone","biscuit","café","oeuf"],(250,)),("makroud","Makroud (3 pièces)",["semoule","dattes","miel"],(200,))],
 "r2":[("tiramisu","Tiramisu",["mascarpone","biscuit","café","oeuf"],(300,)),("creme_caramel","Crème caramel",["lait","oeuf","sucre","caramel"],(200,))],
 "r3":[("brownie","Brownie chocolat",["chocolat","beurre","oeuf","farine","noix"],(250,)),("makroud","Makroud (3 pièces)",["semoule","dattes","miel"],(200,))],
}
SIDES = {
 "r1":[("frites","Frites",["pommes de terre","huile"],(150,)),("pain_ail","Pain à l'ail (4 pièces)",["pain","ail","beurre","persil"],(200,))],
 "r2":[("frites","Frites",["pommes de terre","huile"],(180,)),("nuggets","Nuggets de poulet (6 pièces)",["poulet pané"],(350,))],
 "r3":[("frites","Frites",["pommes de terre","huile"],(150,)),("pain_ail","Pain à l'ail (4 pièces)",["pain","ail","beurre","persil"],(200,))],
}
SUPPS = [("extra_fromage","Supplément fromage",(80,100,150)),("champignons","Supplément champignons",(50,70,100)),
         ("olives","Supplément olives",(40,50,70)),("viande","Supplément viande (poulet, merguez ou kefta)",(100,150,200)),
         ("oeuf","Supplément oeuf",(40,50,60))]

RESTOS = {
 "r1": dict(name="Pizza Timgad", neighborhood="5th of July", address="Cité 5 Juillet, Batna", factor=1.00, idx=0,
            open="08:00", close="21:00", fee=150, free_above=2500, min_order=500,
            payment=["espèces à la livraison"],
            promos=[dict(id="r1_mardi_boisson", days=["mardi"], description="Le mardi : une boisson Soda 33cl offerte pour chaque pizza Large commandée.")]),
 "r2": dict(name="Le Four d'Or", neighborhood="Al-Argob", address="Quartier Al-Argob, Batna", factor=1.10, idx=1,
            open="09:00", close="22:00", fee=200, free_above=3000, min_order=700,
            payment=["espèces à la livraison","carte Edahabia (au restaurant uniquement)"],
            promos=[dict(id="r2_remise_10", days=["tous les jours"], description="10% de remise sur le sous-total pour toute commande d'au moins 3000 DA (hors frais de livraison).")]),
 "r3": dict(name="Pizza Chélia", neighborhood="Cub", address="Quartier Cub, Batna", factor=1.05, idx=2,
            open="10:00", close="22:00", fee=100, free_above=None, min_order=400,
            payment=["espèces à la livraison","BaridiMob"],
            promos=[dict(id="r3_jeudi_livraison", days=["jeudi"], description="Le jeudi : livraison gratuite, sans minimum d'achat.")]),
}

def build(rid, R):
    f, i = R["factor"], R["idx"]
    items = []
    for key, name, ings, base in SHARED + UNIQUE[rid]:
        items.append(dict(id=f"{rid}_{key}", name=name, category="pizza", ingredients=ings,
                          allergens=allergens(ings), prices={s: r50(p*f) for s, p in zip("SML", base)}))
    for key, name, sizes in DRINKS:
        items.append(dict(id=f"{rid}_{key}", name=name, category="boisson", ingredients=[], allergens=[],
                          prices={s: v[i] for s, v in sizes.items()}))
    for cat, src in (("dessert", DESSERTS[rid]), ("accompagnement", SIDES[rid])):
        for key, name, ings, pr in src:
            items.append(dict(id=f"{rid}_{key}", name=name, category=cat, ingredients=ings,
                              allergens=allergens(ings, dough=False), prices={"portion": pr[0]}))
    supps = [dict(id=f"{rid}_{k}", name=n, prices={s: r10(p*f) for s, p in zip("SML", pr)}) for k, n, pr in SUPPS]
    free = f"Livraison offerte dès {R['free_above']} DA d'achat." if R["free_above"] else "Pas de seuil de livraison gratuite."
    oh = f"{R['open']} - {R['close']}"
    faq = [
     dict(q="Quels sont vos horaires d'ouverture ?", a=f"{R['name']} est ouvert tous les jours de {oh}."),
     dict(q="Livrez-vous dans tout Batna ?", a=f"Oui, {R['name']} livre partout dans la ville de Batna. Temps de livraison estimé : 30 à 45 minutes."),
     dict(q="Combien coûte la livraison ?", a=f"Les frais de livraison sont de {R['fee']} DA. {free}"),
     dict(q="Y a-t-il une commande minimum ?", a=f"Oui, la commande minimum pour une livraison est de {R['min_order']} DA (hors frais de livraison)." if rid!="r3" else f"Oui, la commande minimum est de {R['min_order']} DA (hors frais de livraison), sauf le jeudi où la livraison est gratuite sans minimum."),
     dict(q="Quels sont les moyens de paiement ?", a="Paiement accepté : " + ", ".join(R["payment"]) + "."),
     dict(q="Quelles sont les tailles de pizza ?", a="S (petite, 20 cm), M (moyenne, 30 cm) et L (grande, 40 cm). Les boissons et desserts ont leurs propres formats indiqués dans le menu."),
     dict(q="Y a-t-il des promotions ?", a=" ".join(p["description"] for p in R["promos"])),
     dict(q="Comment connaître les allergènes ?", a="Les allergènes de chaque plat sont indiqués dans le menu. Toutes nos pizzas contiennent du gluten (pâte) ; la plupart contiennent du lait (fromage). Pour une allergie sévère, merci de le signaler à la commande."),
     dict(q="Puis-je modifier ou annuler ma commande ?", a="Oui, tant que la commande n'est pas partie en livraison. Il suffit de nous contacter avec votre numéro de téléphone."),
     dict(q="Où se trouve le restaurant ?", a=f"{R['name']} se trouve à {R['address']} (quartier {R['neighborhood']})."),
    ]
    return dict(id=rid, name=R["name"], neighborhood=R["neighborhood"], address=R["address"], currency="DA",
        hours=dict(days="tous les jours", open=R["open"], close=R["close"]),
        delivery=dict(zone="toute la ville de Batna", fee=R["fee"], free_above=R["free_above"], min_order=R["min_order"], estimated_minutes="30-45"),
        payment=R["payment"], promotions=R["promos"], size_info=dict(S="20 cm", M="30 cm", L="40 cm"),
        menu=items, supplements=supps, faq=faq)

os.makedirs("data", exist_ok=True)
for rid, R in RESTOS.items():
    with open(f"data/{rid}.json", "w", encoding="utf-8") as fh:
        json.dump(build(rid, R), fh, ensure_ascii=False, indent=2)
print("ok")
