"""Sanity checks against handout §2.2. Run: python scripts/check_data.py"""
import json, glob
allp = []
for fn in sorted(glob.glob("data/r*.json")):
    d = json.load(open(fn, encoding="utf-8"))
    ids = [m["id"] for m in d["menu"]]
    assert len(ids) == len(set(ids)), "duplicate ids"
    assert len(d["menu"]) >= 15, "needs >= 15 items"
    assert len(d["faq"]) >= 5 and d["delivery"] and d["promotions"]
    for m in d["menu"]:
        assert m["prices"] and all(isinstance(p, int) and p > 0 for p in m["prices"].values())
        if m["category"] == "pizza":
            s = m["prices"]; assert s["S"] < s["M"] < s["L"], m["id"]
            allp += list(s.values())
    print(f'{d["id"]} {d["name"]:<14} {len(d["menu"])} items, pizza price range {min(m["prices"]["S"] for m in d["menu"] if m["category"]=="pizza")}-{max(m["prices"]["L"] for m in d["menu"] if m["category"]=="pizza")} DA')
print("global pizza range:", min(allp), "-", max(allp), "DA")
assert min(allp) == 300 and max(allp) == 2000
print("ALL CHECKS PASSED")
