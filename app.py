import logging, os, uuid
import pandas as pd, streamlit as st
from dotenv import load_dotenv
import core
import auth

load_dotenv()
st.set_page_config("OrderGenius AI", "📦", layout="wide")
if not auth.render_auth():
    st.stop()
st.markdown("""<style>
.stApp{background:#f8fafc} h1,h2,h3{color:#0b1f44;letter-spacing:-.02em}
[data-testid="stSidebar"]{background:#0b1f44} [data-testid="stSidebar"] *{color:#e8eefc}
.hero{background:linear-gradient(120deg,#0b1f44,#0f766e 70%,#10b981);border-radius:18px;padding:28px 32px;margin-bottom:18px}
.hero h2,.hero p{color:#fff;margin:0;padding:2px 0}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:14px;box-shadow:0 2px 12px #0b1f4410}
.stButton button{border-radius:10px;font-weight:600}</style>""", unsafe_allow_html=True)
def replace_catalog(data):
    tmp = core.BASE/"data/upload.xlsx"; live = core.BASE/"data/catalog.xlsx"
    try:
        tmp.parent.mkdir(exist_ok=True); tmp.write_bytes(data); core.load(tmp)
        if live.exists(): live.replace(live.with_suffix(".bak.xlsx"))
        tmp.replace(live); st.session_state.draft = None
    except Exception:
        logging.exception("upload"); st.error("That file is not a valid catalog. Nothing was changed."); return
    st.rerun()

try: products, customers = core.load()
except Exception:
    logging.exception("catalog"); st.error("Could not read data/catalog.xlsx. Upload a valid catalog.")
    f = st.file_uploader("Catalog (.xlsx)", ["xlsx"])
    if f: replace_catalog(f.getvalue())
    st.stop()
by_sku = {p["sku"]: p for p in products}
label = lambda s: f"{by_sku[s]['item_name']} · {by_sku[s]['finish']} · {s}"
S = st.session_state
S.setdefault("draft", None)

st.sidebar.title("📦 OrderGenius AI")
st.sidebar.caption("Intelligent B2B order intake")

if st.session_state.get("auth_user"):
    st.sidebar.success(
        f"Welcome, {st.session_state.auth_user['full_name']}"
    )

if st.sidebar.button("Logout", use_container_width=True):
    auth.logout()
page = st.sidebar.radio("Menu", ["New order", "Order history", "Product catalog", "Settings"], label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.caption("Visinory Minds · B2B Supply Chain & Operations")
st.title(page)

if page == "New order":
    st.markdown('<div class="hero"><h2>Welcome to OrderGenius AI</h2><p>Turning Unstructured Orders into Structured Business Data</p></div>', unsafe_allow_html=True)
    st.caption("1. Paste or upload the order · 2. Process · 3. Resolve any flags · 4. Confirm. Include size, material, quantity and unit for each product.")
    if st.button("Try a sample message"):
        S.msg = f"5 box {products[0]['sku']}\n200 nos {next(p for p in products if p['category'] == 'Hex Nut')['item_name']}"
    who = st.selectbox("Customer (optional)", [""] + [f"{c['customer_id']} · {c['company']}" for c in customers])
    text = st.text_area("Customer message", key="msg", height=130, placeholder="e.g. 5 box M8 x 30 hex bolt MS\n200 nos M8 hex nut")
    up = st.file_uploader("Or upload a TXT or text-based PDF", ["txt", "pdf"], help="Images and scanned PDFs are not supported.")
    if st.button("Process order", type="primary"):
        try:
            if up and up.name.lower().endswith(".pdf"):
                import fitz
                text += "\n" + "\n".join(pg.get_text() for pg in fitz.open(stream=up.getvalue(), filetype="pdf"))
            elif up: text += "\n" + up.getvalue().decode("utf-8")
        except Exception: logging.exception("upload"); st.error("That file could not be read.")
        if not text.strip(): st.warning("Enter a message or upload a readable file.")
        else:
            with st.spinner("Understanding the order…"):
                items, mode, meta = None, "Groq AI", {}
                if os.getenv("GROQ_API_KEY"):
                    try: meta, items = core.parse_ai(text, products)
                    except Exception as e: logging.error("Groq failed: %s", type(e).__name__)
                if items is None: items, mode = core.parse_offline(text), "Offline rules (AI unavailable)"
            S.draft = {"token": uuid.uuid4().hex, "mode": mode, "message": text, "items": items, **meta}
    d = S.draft
    if not d: st.info("Paste a message and select **Process order**. You can review everything before saving."); st.stop()
    st.subheader("Review"); st.caption(f"Read with: {d['mode']}")
    if "Offline" in d["mode"]: st.warning("AI is unavailable, so basic English rules were used. Check each line, or add items manually.")
    if st.button("➕ Add item manually"): d["items"].append({"description": "", "quantity": None, "unit": None})
    name = st.text_input("Customer name", value=who or d.get("customer_name", ""), key="n"+d["token"]+who)
    notes = st.text_input("Order notes", value=d.get("notes", ""), key="o"+d["token"])
    lines, ok = [], True
    for n, it in enumerate(d["items"]):
        k = f"{d['token']}{it.setdefault('id', uuid.uuid4().hex)}"
        with st.container(border=True):
            status, cands = core.match(it["description"], products)
            st.markdown(f"**{it['description'] or 'Manual item'}**")
            options = [p["sku"] for p in cands] or list(by_sku)
            sku = st.selectbox("Product" + ("" if status == "Valid" else f" ({status}: please choose)"), options,
                               index=0 if status == "Valid" else None, format_func=label, key="p"+k)
            a, b, c = st.columns([2, 2, 1])
            qty = a.number_input("Quantity", min_value=0.0, value=it["quantity"] if it["quantity"] and it["quantity"] > 0 else None, key="q"+k)
            raw = str(it["unit"] or "").lower().strip(".")
            units = by_sku[sku]["units"] if sku else []
            guess = core.UNITS.get(raw)
            unit = b.selectbox("Unit", units, index=units.index(guess) if guess in units else None, key=f"u{k}{sku}")
            if c.button("Remove", key="r"+k): d["items"].pop(n); st.rerun()
            if not sku: ok = False; st.warning(status); continue
            p = by_sku[sku]
            st.caption(" · ".join(f"{k.replace('_', ' ').title()}: {p[k]}" for k in ("sku", "category", "material", "grade", "finish", "size", "length_mm", "standard") if p[k] != ""))
            state, msg = core.check(p, qty, unit)
            if state != "Valid" and not unit and raw and guess not in units: state, msg = "Invalid Unit", f"“{raw}” is not allowed. Choose: {', '.join(units)}"
            if state == "Valid": st.success(f"Valid {msg}"); lines.append((p, qty, unit))
            else: ok = False; st.error(f"{state}: {msg}")
    agreed = st.checkbox("The customer has confirmed these items", key="ok"+d["token"])
    if st.button("Confirm order", type="primary", disabled=not (ok and lines and agreed)):
        try:
            oid = core.save(d["token"], name, d["message"] + (f"\nNotes: {notes}" if notes else ""), lines); S.draft = None
            st.success(f"Order {oid} saved.")
        except core.sqlite3.IntegrityError: st.warning("This order was already saved.")
        except Exception: logging.exception("save"); st.error("The order could not be saved. Please try again.")
elif page == "Order history":
    try:
        c = core.db()
        df = pd.read_sql("SELECT id, created, customer, status, sku, item_name, quantity, unit, details, message FROM orders JOIN items ON id=order_id ORDER BY created DESC", c)
        c.close()
        q = st.text_input("Search by order ID, customer, SKU or product")
        who = st.multiselect("Filter by customer", sorted(df.customer.fillna("").unique()))
        day = st.date_input("Filter by date", value=None)
        if q: df = df[df.astype(str).apply(lambda r: q.lower() in " ".join(r).lower(), axis=1)]
        if who: df = df[df.customer.isin(who)]
        if day: df = df[df.created.str.startswith(str(day))]
        if df.empty: st.info("No matching orders yet.")
        for oid, g in df.groupby("id", sort=False):
            r = g.iloc[0]
            with st.expander(f"{oid} · {r.created} · {r.customer or 'No customer'} · {len(g)} item(s) · {r.status}"):
                st.dataframe(g[["sku", "item_name", "quantity", "unit", "details"]], hide_index=True)
                st.text(r.message)
    except Exception: logging.exception("history"); st.error("Order history is unavailable.")
elif page == "Settings":
    st.subheader("AI service")
    if os.getenv("GROQ_API_KEY"): st.success("Groq API key is configured (the connection is checked when you process an order).")
    else: st.warning("No Groq API key. Add GROQ_API_KEY to .env and restart. Offline rules are in use.")
    st.subheader("Catalog")
    st.caption(f"{len(products)} products · {len(customers)} customers")
    if st.button("Reload catalog"): S.draft = None; st.rerun()
    new = st.file_uploader("Replace the catalog (.xlsx, same columns). The old file is kept as a backup.", ["xlsx"])
    if new and st.button("Use this catalog"): replace_catalog(new.getvalue())
    st.subheader("About")
    st.write("OrderGenius AI · Intelligent B2B Order Intake Assistant")
    st.write("Visinory Minds: M. Navya Sahithi, T. Tejaswini, CH. J Jyothi, S. Mamatha, K. SowbhgyaLakshmi")
else:
    q = st.text_input("Search products by SKU, name, nickname or specification")
    df = pd.DataFrame(products)[core.COLS].astype(str)
    if q: df = df[df.apply(lambda r: q.lower() in " ".join(r).lower(), axis=1)]
    st.caption(f"{len(df)} products")
    st.dataframe(df, hide_index=True, use_container_width=True)