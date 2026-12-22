import json, os, re, sqlite3, uuid, datetime as dt
from pathlib import Path
import pandas as pd
from rapidfuzz import fuzz

BASE = Path(__file__).parent
COLS = "sku item_name category material grade finish size length_mm standard valid_units pieces_per_box_or_pkt common_nicknames".split()
UNITS = {"nos":"nos","no":"nos","pc":"nos","pcs":"nos","piece":"nos","pieces":"nos","box":"box","boxes":"box",
         "pkt":"pkt","pkts":"pkt","packet":"pkt","packets":"pkt","kg":"kg","kgs":"kg","mtr":"mtr","mtrs":"mtr","meter":"mtr","meters":"mtr","m":"mtr"}

def load(path=BASE/"data/catalog.xlsx"):
    """Return (products, customers). One sheet holds both tables."""
    raw = pd.read_excel(path, header=None, dtype=object)
    def table(key):
        hits = raw.index[raw[0] == key]
        if not len(hits): return []
        head, rows = raw.loc[hits[0]], []
        for _, r in raw.loc[hits[0]+1:].iterrows():
            if pd.isna(r[0]): break
            rows.append({str(h): ("" if pd.isna(v) else v) for h, v in zip(head, r) if pd.notna(h)})
        return rows
    products = table("sku")
    if not products or set(COLS) - set(products[0]): raise ValueError("Catalog is empty or missing required columns")
    for p in products:
        p["units"] = str(p["valid_units"]).split("|")
        p["nicks"] = [n.strip().lower() for n in str(p["common_nicknames"]).split(";") if n.strip()]
    return products, table("customer_id")

def norm(s): return " ".join(re.sub(r"[^a-z0-9.\-]+", " ", str(s).lower().replace("×", "x")).split())

MATERIAL = {r"ss ?304|ss|stainless( steel)?":"Stainless Steel", r"ms|mild steel":"Mild Steel", r"carbon steel":"Carbon Steel",
            r"spring steel":"Spring Steel", r"alloy steel":"Alloy Steel"}
FINISH = {r"zinc( plated)?|zp":"Zinc Plated", r"black( oxide)?":"Black Oxide", r"plain":"Plain"}

def match(text, products):
    """Return (status, candidate products). Never relaxes a stated specification."""
    t = norm(text)
    for p in products:
        if re.search(rf"(?<![\w-]){re.escape(p['sku'].lower())}(?![\w-])", t) or t == norm(p["item_name"]):
            return "Valid", [p]
    phrases = {(norm(n), p["category"]) for p in products for n in p["nicks"] + [p["category"]]}
    found = [(len(n), n, c) for n, c in phrases if re.search(rf"\b{n}(s|es)?\b", t)]
    if not found:  # typo tolerance
        w = t.split()
        grams = [" ".join(w[i:i+k]) for k in (1, 2, 3) for i in range(len(w)-k+1)]
        found = [(len(n), g, c) for n, c in phrases for g in grams if fuzz.ratio(n, g) >= 82]
    if not found: return "Product Not Found", []
    _, phrase, cat = max(found)
    c = [p for p in products if p["category"] == cat]
    rest = re.sub(rf"\b{re.escape(phrase)}(s|es)?\b", " ", t)
    def take(pattern, field, value=None):
        nonlocal c, rest
        m = re.search(pattern, rest)
        if m:
            v = value or m.group(1)
            c = [p for p in c if str(p[field]).lower().removesuffix(".0") == str(v).lower()]
            rest = rest[:m.start()] + " " + rest[m.end():]
    take(r"\b(m\d+|\d+g)(?![a-z\d])", "size")
    take(r"(?:\bx ?|\b)(\d+) ?mm\b|\bx ?(\d+)\b", "length_mm", (lambda m: m and (m[1] or m[2]))(re.search(r"(?:\bx ?|\b)(\d+) ?mm\b|\bx ?(\d+)\b", rest)))
    take(r"\b(4\.6|5\.8|8\.8|12\.9|c1022)\b", "grade")
    take(r"\bgrade (\d+)\b", "grade")
    for table, field in ((MATERIAL, "material"), (FINISH, "finish")):
        for pat, val in table.items(): take(rf"\b({pat})\b", field, val)
    take(r"\b((?:is|din) ?\d{3,})\b", "standard")
    if not c: return "Product Not Found", []
    leftover = set(re.findall(r"[a-z0-9]+", rest)) - set("x mm mtr need send want please pls of the a and for size grade".split())
    if len(c) > 1: return "Ambiguous Product", c
    return ("Needs Clarification" if leftover else "Valid"), c

def check(p, qty, unit):
    """Return (status, message) for one matched product."""
    if not qty or qty <= 0: return "Missing Quantity", "Enter a quantity above zero."
    u = UNITS.get(str(unit or "").lower().strip("."))
    if not unit: return "Needs Clarification", f"Choose a unit: {', '.join(p['units'])}"
    if u not in p["units"]: return "Invalid Unit", f"Allowed units: {', '.join(p['units'])}"
    if u in ("nos", "box", "pkt") and qty != int(qty): return "Needs Clarification", "Use a whole number for this unit."
    n = p["pieces_per_box_or_pkt"]
    return "Valid", (f"= {int(qty*n):,} nos ({int(n)} per {u})" if u in ("box", "pkt") and "nos" in p["units"] and n else "")

def parse_offline(text):
    unit = "|".join(sorted(UNITS, key=len, reverse=True))
    out = []
    for line in filter(str.strip, re.split(r"[\n;,]|\band\b", text)):
        m = re.search(rf"(?<![\w.-])(\d+(?:\.\d+)?) ?({unit})\b", line, re.I) or re.match(r"\s*(\d+)()\s", line)
        desc = line[:m.start()] + line[m.end():] if m else line
        out.append({"description": desc.strip(" -:"), "quantity": float(m[1]) if m else None, "unit": (m[2].lower() or None) if m else None})
    return out

def parse_ai(text, products):
    from groq import Groq
    names = sorted({n for p in products for n in p["nicks"]} | {p["category"] for p in products})
    prompt = ('Extract order lines from a B2B hardware message (English, Telugu, Hindi or mixed). Return JSON '
      '{"customer_name":str|null,"notes":str|null (both only if explicitly stated),"items":[{"description":str,"quantity":number|null,"unit":str|null}]}. description: in English, keep every stated '
      'spec (size, length, grade, material, finish) and SKU; add nothing not stated. unit: nos, box, pkt, kg, mtr, the '
      f'customer\'s other word, or null. Known product terms: {names}')
    r = Groq(timeout=30).chat.completions.create(model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), temperature=0,
        response_format={"type":"json_object"}, messages=[{"role":"system","content":prompt},{"role":"user","content":text}])
    data = json.loads(r.choices[0].message.content)
    items = data["items"]
    meta = {k: str(data.get(k) or "") for k in ("customer_name", "notes")}
    return meta, [{"description": str(i["description"]), "quantity": float(i["quantity"]) if i.get("quantity") is not None else None,
             "unit": i.get("unit")} for i in items]

def db(path=BASE/"orders.db"):
    c = sqlite3.connect(path)
    c.executescript("""CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, token TEXT UNIQUE, customer TEXT, created TEXT, status TEXT, message TEXT);
    CREATE TABLE IF NOT EXISTS items(order_id TEXT REFERENCES orders(id), sku TEXT, item_name TEXT, details TEXT, quantity REAL, unit TEXT);""")
    return c

def save(token, customer, message, lines, path=BASE/"orders.db"):
    """lines: [(product, qty, unit)]. Revalidates, then writes in one transaction."""
    if not lines or any(check(*l)[0] != "Valid" for l in lines): raise ValueError("Order has unresolved items")
    oid = "OG-" + uuid.uuid4().hex[:8].upper()
    c = db(path)
    try:
        with c:
            c.execute("INSERT INTO orders VALUES(?,?,?,?,?,?)", (oid, token, customer, dt.datetime.now().isoformat(" ", "seconds"), "Confirmed", message))
            c.executemany("INSERT INTO items VALUES(?,?,?,?,?,?)", [(oid, p["sku"], p["item_name"],
                json.dumps({**{k: p[k] for k in COLS[2:9]}, "validation": " ".join(check(p, q, u))}, default=str) , q, UNITS[u.lower().strip('.')]) for p, q, u in lines])
    finally: c.close()
    return oid
