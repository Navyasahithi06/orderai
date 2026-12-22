# OrderGenius AI
Message → AI reading → catalog match → validation → review → confirm → SQLite.

## Run (Windows PowerShell, Python 3.10+, from this folder)
    py -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    Copy-Item .env.example .env   # then add GROQ_API_KEY
    .\.venv\Scripts\python -m streamlit run app.py
Tests: `.\.venv\Scripts\python -m pytest`

## Decisions
- No presentation or full brief was available; the second brief was cut off in its tech stack section.
- The sheet holds 84 products and a 12-customer table; both are read from it unchanged.
- Specs are never relaxed. Unclear matches and unrecognised words need a manual choice.
- box/pkt show piece equivalents only when the product allows nos. No other conversions.

## Limitations
- Live Groq calls are untested (no API key).
- Offline fallback is basic English only.
- Uploads: TXT and text PDFs; no image or scanned-PDF OCR.
- Single user, no login.
