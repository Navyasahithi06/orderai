import sqlite3, pytest, core
from streamlit.testing.v1 import AppTest
P, C = core.load()
S = {p["sku"]: p for p in P}
def test_load(): assert len(P) == 84 and len(C) == 12
def test_match():
    assert core.match("HB-MS-M6-25", P)[1][0]["sku"] == "HB-MS-M6-25"
    assert core.match(P[0]["item_name"], P)[0] == "Valid"
    assert core.match("shatkon bolt", P)[0] == "Ambiguous Product"
    assert core.match("M99 hex bolt", P)[0] == "Product Not Found"
    assert core.match("brass M6 hex nut", P)[0] != "Valid"
def test_units():
    p = S["HB-MS-M6-25"]
    assert core.check(p, 2, "box") == ("Valid", "= 200 nos (100 per box)")
    assert core.check(p, 2, "mtr")[0] == "Invalid Unit"
    assert core.check(p, None, "nos")[0] == "Missing Quantity"
    assert core.check(p, 2, None)[0] == "Needs Clarification"
def test_db(tmp_path):
    path, line = tmp_path/"t.db", [(S["HB-MS-M6-25"], 2, "box")]
    core.save("a", "C001", "m", line, path)
    with pytest.raises(sqlite3.IntegrityError): core.save("a", "C001", "m", line, path)
    with pytest.raises(ValueError): core.save("b", "", "m", [(S["HB-MS-M6-25"], 0, "box")], path)
    assert core.db(path).execute("select count(*) from items").fetchone()[0] == 1
def test_end_to_end(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(core.save, "__defaults__", (tmp_path/"e.db",))
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    at.text_area[0].input("5 box HB-MS-M6-25"); next(b for b in at.button if b.label == "Process order").click().run()
    at.checkbox[0].check().run()
    next(b for b in at.button if b.label == "Confirm order").click().run()
    assert not at.exception and "saved" in at.success[-1].value
def test_pages_and_sample(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(core.save, "__defaults__", (tmp_path/"e.db",))
    monkeypatch.setattr(core.db, "__defaults__", (tmp_path/"e.db",))
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    next(b for b in at.button if b.label == "Try a sample message").click().run()
    next(b for b in at.button if b.label == "Process order").click().run()
    at.checkbox[0].check().run()
    next(b for b in at.button if b.label == "Confirm order").click().run()
    assert "saved" in at.success[-1].value
    for page in ("Order history", "Product catalog", "Settings"):
        at.sidebar.radio[0].set_value(page).run(); assert not at.exception and not at.error
