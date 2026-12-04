"""Order replies are written by Python from the engine's state, so a price shown during ordering is always
the computed one. Three languages: French, arabizi, Arabic."""
from __future__ import annotations

from typing import Dict, List

from .data import get_menu_item, get_restaurant, get_supplement, load_restaurants
from .errors import OrderError

T: Dict[str, Dict[str, str]] = {
    "fr": {
        "choose_resto": "Chez quel restaurant voulez-vous commander ? {list}",
        "ask_items": "Que voulez-vous commander ?",
        "ask_size": "Quelle taille pour {item} ? ({sizes})",
        "ask_quantity": "Combien de {item} ?",
        "ask_address": "Quelle est votre adresse de livraison ?",
        "ask_phone": "Quel est votre numéro de téléphone ?",
        "minimum_order": "Commande minimum : {minimum} DA (actuel : {subtotal} DA, il manque {shortfall} DA).",
        "recap": "Récapitulatif :", "confirm?": "Vous confirmez ? (oui / non)",
        "confirmed": "✅ Commande confirmée ! Livraison estimée : {minutes} min.",
        "locked": "Votre commande est déjà confirmée. Utilisez « Nouvelle commande » pour recommencer.",
        "reject": "D'accord, rien n'est confirmé. Que voulez-vous changer ?",
        "ok": "C'est noté.", "unclear": "Désolé, je n'ai pas compris. Pouvez-vous reformuler ?",
        "subtotal": "Sous-total", "discount": "Remise", "delivery": "Livraison", "total": "Total", "free": "Offert",
        "without": "sans", "address": "Adresse", "phone": "Téléphone",
        "ITEM_NOT_ON_MENU": "❌ « {requested} » n'est pas au menu de {resto}.", "elsewhere": " Disponible chez : {where}.",
        "INVALID_SIZE": "❌ La taille « {requested} » n'existe pas pour {item}. Tailles : {sizes}.",
        "INGREDIENT_NOT_IN_ITEM": "❌ {item} ne contient pas « {requested} ».",
        "INVALID_SUPPLEMENT": "❌ Supplément « {requested} » indisponible.",
        "SUPPLEMENT_NOT_ALLOWED": "❌ Les suppléments sont réservés aux pizzas.",
        "INVALID_PHONE": "❌ Numéro de téléphone invalide.", "INVALID_ADDRESS": "❌ Adresse incomplète.",
        "INVALID_QUANTITY": "❌ Quantité invalide (1 à 50).",
        "AMBIGUOUS_LINE": "Précisez l'article concerné.", "AMBIGUOUS_ITEM": "Lequel voulez-vous : {options} ?",
        "LINE_NOT_FOUND": "Cet article n'est pas dans votre panier.",
        "RESTAURANT_LOCKED": "❌ Une commande concerne un seul restaurant.",
        "generic": "❌ Je ne peux pas faire cette modification.",
    },
    "arabizi": {
        "choose_resto": "Men ina restaurant t7eb tcommandi ? {list}",
        "ask_items": "Wach t7eb tcommandi ?",
        "ask_size": "Ina taille l {item} ? ({sizes})",
        "ask_quantity": "Chhal men {item} ?",
        "ask_address": "3tini l'adresse ta3 livraison.",
        "ask_phone": "3tini numéro ta3 téléphone.",
        "minimum_order": "Minimum commande : {minimum} DA (daba : {subtotal} DA, mazal {shortfall} DA).",
        "recap": "Récap ta3 commande :", "confirm?": "Tconfirmi ? (ih / lala)",
        "confirmed": "✅ La commande tconfirmat ! Livraison f {minutes} min.",
        "locked": "La commande deja confirmée. Dir « Nouvelle commande » bach tbda men jdid.",
        "reject": "Sahit, ma confirmina walou. Wach t7eb tbeddel ?",
        "ok": "Sahit, tsejlet.", "unclear": "Smahli, ma fhemtch. 3awed b tari9a okhra ?",
        "subtotal": "Sous-total", "discount": "Remise", "delivery": "Livraison", "total": "Total", "free": "Batel",
        "without": "bla", "address": "Adresse", "phone": "Téléphone",
        "ITEM_NOT_ON_MENU": "❌ « {requested} » makanch f menu ta3 {resto}.", "elsewhere": " Kayen 3and : {where}.",
        "INVALID_SIZE": "❌ Taille « {requested} » makanch l {item}. Les tailles : {sizes}.",
        "INGREDIENT_NOT_IN_ITEM": "❌ {item} ma fihch « {requested} ».",
        "INVALID_SUPPLEMENT": "❌ Supplément « {requested} » makanch.",
        "SUPPLEMENT_NOT_ALLOWED": "❌ Les suppléments ghir l les pizzas.",
        "INVALID_PHONE": "❌ Numéro ta3 téléphone machi s7i7.", "INVALID_ADDRESS": "❌ L'adresse na9sa.",
        "INVALID_QUANTITY": "❌ Quantité machi s7i7a (1 - 50).",
        "AMBIGUOUS_LINE": "Gouli ina article.", "AMBIGUOUS_ITEM": "Ina wa7da t7eb : {options} ?",
        "LINE_NOT_FOUND": "Had l'article makanch f panier.",
        "RESTAURANT_LOCKED": "❌ Commande wa7da = restaurant wa7ed.",
        "generic": "❌ Ma nqderch ndir had la modification.",
    },
    "ar": {
        "choose_resto": "من أي مطعم تحب تطلب؟ {list}",
        "ask_items": "واش تحب تطلب؟",
        "ask_size": "أي حجم لـ {item}؟ ({sizes})",
        "ask_quantity": "شحال من {item}؟",
        "ask_address": "أعطيني عنوان التوصيل.",
        "ask_phone": "أعطيني رقم الهاتف.",
        "minimum_order": "الحد الأدنى للطلب: {minimum} دج (الحالي: {subtotal} دج، الناقص: {shortfall} دج).",
        "recap": "ملخص الطلب:", "confirm?": "تأكد الطلب؟ (إيه / لا)",
        "confirmed": "✅ تم تأكيد الطلب! مدة التوصيل: {minutes} دقيقة.",
        "locked": "الطلب مؤكد من قبل. ابدأ طلباً جديداً.",
        "reject": "حسناً، لم نؤكد شيئاً. واش تحب تبدل؟",
        "ok": "تم التسجيل.", "unclear": "سمحلي، ما فهمتش. عاود بطريقة أخرى؟",
        "subtotal": "المجموع الفرعي", "discount": "التخفيض", "delivery": "التوصيل", "total": "المجموع", "free": "مجاناً",
        "without": "بلا", "address": "العنوان", "phone": "الهاتف",
        "ITEM_NOT_ON_MENU": "❌ «{requested}» غير موجود في قائمة {resto}.", "elsewhere": " متوفر عند: {where}.",
        "INVALID_SIZE": "❌ الحجم «{requested}» غير متوفر لـ {item}. الأحجام: {sizes}.",
        "INGREDIENT_NOT_IN_ITEM": "❌ {item} ما فيهش «{requested}».",
        "INVALID_SUPPLEMENT": "❌ الإضافة «{requested}» غير متوفرة.",
        "SUPPLEMENT_NOT_ALLOWED": "❌ الإضافات للبيتزا فقط.",
        "INVALID_PHONE": "❌ رقم الهاتف غير صحيح.", "INVALID_ADDRESS": "❌ العنوان ناقص.",
        "INVALID_QUANTITY": "❌ الكمية غير صحيحة (1 إلى 50).",
        "AMBIGUOUS_LINE": "حدد المنتج المقصود.", "AMBIGUOUS_ITEM": "أي واحد تحب: {options}؟",
        "LINE_NOT_FOUND": "هذا المنتج ليس في السلة.",
        "RESTAURANT_LOCKED": "❌ الطلب الواحد من مطعم واحد.",
        "generic": "❌ لا يمكن إجراء هذا التعديل.",
    },
}


# Handles error line.
def error_line(lang: str, e: OrderError, rid) -> str:
    t, d = T[lang], e.details
    resto = get_restaurant(rid) if rid else None
    item = ""
    if resto and d.get("item_id"):
        entry = get_menu_item(resto["id"], d["item_id"])
        item = entry["name"] if entry else str(d["item_id"])
    template = t.get(e.code, t["generic"])
    text = template.format(requested=d.get("requested", d.get("item_id", "")), item=item,
                           resto=resto["name"] if resto else "", sizes=", ".join(d.get("valid_sizes", [])),
                           options=", ".join(d.get("options", [])))
    if e.code == "ITEM_NOT_ON_MENU" and d.get("available_at"):
        text += t["elsewhere"].format(where=", ".join(load_restaurants()[r]["name"] for r in d["available_at"]))
    return text


# Handles ticket text.
def ticket_text(lang: str, ticket) -> str:
    t, rid = T[lang], ticket.restaurant
    out: List[str] = [f"{t['recap']} {get_restaurant(rid)['name']}"]
    for l in ticket.items:
        item = get_menu_item(rid, l.item_id)
        unit = item["prices"][l.size] + sum(get_supplement(rid, s)["prices"][l.size] for s in l.supplements)
        s = f"• {l.quantity} × {item['name']} ({l.size})"
        if l.removed_ingredients:
            s += f", {t['without']} {', '.join(l.removed_ingredients)}"
        if l.supplements:
            s += ", + " + ", ".join(get_supplement(rid, x)["name"] for x in l.supplements)
        out.append(f"{s} : {unit * l.quantity} DA")
    for f in ticket.free_items:
        out.append(f"• {t['free']} : {f.quantity} × {get_menu_item(rid, f.item_id)['name']} ({f.size})")
    p = ticket.pricing
    out.append(f"{t['subtotal']} : {p.subtotal} DA")
    if p.discount:
        out.append(f"{t['discount']} : -{p.discount} DA")
    out.append(f"{t['delivery']} : {p.delivery_fee} DA")
    out.append(f"**{t['total']} : {p.total} DA**")
    out.append(f"{t['address']} : {ticket.customer.address}\n{t['phone']} : {ticket.customer.phone}")
    return "\n".join(out)


# What to say about the order's current state (the one or two next questions, or the recap).
def next_step(lang: str, session) -> List[str]:
    """What to say about the order's current state (the one or two next questions, or the recap)."""
    t = T[lang]
    o = session.order
    if o.restaurant is None:
        names = ", ".join(r["name"] for r in load_restaurants().values())
        return [t["choose_resto"].format(list=names)]
    if session.status.value == "RECAP":
        return [ticket_text(lang, session.recap()), t["confirm?"]]
    out = []
    for m in session.missing_fields():
        if m.field == "items":
            return [t["ask_items"]]
        name = get_menu_item(o.restaurant, m.item_id)["name"] if m.item_id else ""
        if m.field == "size":
            out.append(t["ask_size"].format(item=name, sizes=", ".join(m.info["valid_sizes"])))
        elif m.field == "quantity":
            out.append(t["ask_quantity"].format(item=name))
        elif m.field in ("address", "phone"):
            out.append(t[f"ask_{m.field}"])
        elif m.field == "minimum_order":
            out.append(t["minimum_order"].format(**m.info))
        if len(out) == 2:
            break
    return out
