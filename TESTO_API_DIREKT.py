import base64
import json
import sys
from pathlib import Path

import requests

BASE_URL = "https://qkbscrap-production.up.railway.app"
NIPT = sys.argv[1].strip().upper() if len(sys.argv) > 1 else input("Vendos NIPT: ").strip().upper()
DOC_TYPE = sys.argv[2].strip().lower() if len(sys.argv) > 2 else "simple"

payload = {"nipt": NIPT, "doc_type": DOC_TYPE}
print("POST", BASE_URL + "/api/v1/documents")
print("Payload:", json.dumps(payload, ensure_ascii=False))

try:
    r = requests.post(BASE_URL + "/api/v1/documents", json=payload, timeout=(10, 180))
except Exception as e:
    print("GABIM LIDHJE:", repr(e))
    raise SystemExit(1)

print("Status:", r.status_code)
print("Content-Type:", r.headers.get("content-type"))
print("Bytes:", len(r.content))

out = Path(f"{NIPT}_{DOC_TYPE}.pdf")

if r.content[:5] == b"%PDF-":
    out.write_bytes(r.content)
    print("PDF u ruajt:", out.resolve())
    raise SystemExit(0)

# API-ja jote kthen JSON me base64_data, jo PDF direkt.
try:
    data = r.json()
except Exception:
    print("Response sample:")
    print(r.text[:2000])
    raise SystemExit(1)

print("JSON keys:", list(data.keys()))

b64 = (
    data.get("base64_data")
    or data.get("base64Data")
    or data.get("pdf_base64")
    or data.get("base64")
    or data.get("data")
)

if not isinstance(b64, str) or len(b64) < 100:
    print("Nuk gjeta base64 PDF në JSON. Sample:")
    safe = dict(data)
    for k, v in list(safe.items()):
        if isinstance(v, str) and len(v) > 300:
            safe[k] = f"<string i gjatë, {len(v)} karaktere>"
    print(json.dumps(safe, ensure_ascii=False, indent=2)[:3000])
    raise SystemExit(1)

try:
    if b64.lower().startswith("data:") and "," in b64:
        b64 = b64.split(",", 1)[1]
    pdf = base64.b64decode(b64, validate=False)
except Exception as e:
    print("Gabim decode base64:", repr(e))
    raise SystemExit(1)

if not (pdf[:5] == b"%PDF-" or b"%PDF-" in pdf[:500]):
    print("Base64 u decode, por nuk duket PDF. Fillimi:", pdf[:30])
    raise SystemExit(1)

filename = data.get("filename") or out.name
out = Path(filename)
out.write_bytes(pdf)
print("PDF u mor nga JSON/base64_data dhe u ruajt:", out.resolve())
