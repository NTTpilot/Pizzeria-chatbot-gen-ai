# All failures (choose 3 real ones for failures_selected.json; verify each cause yourself)

## o13 (mixed)
Suggested cause: wrong items, pricing; engine messages: BAD_ACTION (compare model_output with the customer message in results.json)
- user: Une pizza Merguez en L avec supplément fromage
  - actions: `[{"type": "add_item", "item": "merguez", "size": "L", "quantity": 1, "supplements": ["extra_fromage"]}]`
- user: ajoute aussi des olives dessus
  - actions: `[]`
- user: adresse : Cub, rue des Frères Kaci n°5. tel 0664 78 90 12
  - actions: `[{"type": "set_address", "address": "Cub, rue des Frères Kaci n°5."}, {"type": "set_phone", "phone": "0664789012"}]`
- user: oui confirme
  - actions: `[{"type": "confirm"}]`

## q02 [rag] (fr)
Q: Quel restaurant a la Margherita en taille L la moins chère, et à quel prix ?
Expected: Pizza Timgad : 600 DA (contre 650 DA chez Le Four d'Or, 650 DA chez Pizza Chélia).
Got: Restaurant Pizza Chélia a la Margherita en taille L au prix le moins cher, à 650 DA.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q08 [rag] (arabizi)
Q: chkoun fihom livraison gratuite nhar el khemis ?
Expected: Pizza Chélia : livraison gratuite le jeudi, sans minimum d'achat.
Got: Oui, à partir de 400 DA (hors frais de livraison) pour la livraison gratuite le jeudi.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q13 [rag] (arabizi)
Q: wach kayen minimum commande 3and Le Four d'Or ?
Expected: Oui : 700 DA minimum (hors frais de livraison).
Got: Commande minimum pour 3000 DA (hors frais de livraison) pour bénéficier de la promotion.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q14 [rag] (arabizi)
Q: kifach nkhalles 3and Pizza Chélia ?
Expected: Espèces à la livraison ou BaridiMob.
Got: Pizza Chélia nukhalles 3and quartier Cub.
Suggested cause: retrieval miss: ['BaridiMob'] not in the retrieved chunks

## q15 [rag] (mixed)
Q: Wach men dessert 3and Le Four d'Or ma fihch gluten ?
Expected: La Crème caramel (le Tiramisu contient du gluten via le biscuit).
Got: Dessert "Tiramisu" à Le Four d'Or contient du gluten.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q09 [full] (ar)
Q: شحال سعر بيتزا رويال الكبيرة في بيتزا تيمقاد؟
Expected: La Royale en taille L chez Pizza Timgad coûte 1800 DA.
Got: البيتزا روئال الكبيرة في بيتزا تيمقاد تكلف 900 DA.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q12 [full] (fr)
Q: Quelle est la pizza la plus chère de tous les restaurants, et chez qui ?
Expected: La Royale en taille L chez Le Four d'Or : 2000 DA.
Got: La pizza la plus chère est la "Royale" de Restaurant Pizza Chélia, au prix de 1900 DA pour la taille L.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q14 [full] (arabizi)
Q: kifach nkhalles 3and Pizza Chélia ?
Expected: Espèces à la livraison ou BaridiMob.
Got: Pizza Chélia contient du gluten (pâte) et du lait (fromage) dans ses pizzas.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

## q15 [full] (mixed)
Q: Wach men dessert 3and Le Four d'Or ma fihch gluten ?
Expected: La Crème caramel (le Tiramisu contient du gluten via le biscuit).
Got: Dessert "Tiramisu" de Le Four d'Or contient du gluten.
Suggested cause: generation or language understanding: the information was in the context (read the answer)

