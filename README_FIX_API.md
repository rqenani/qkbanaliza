# FIX base64_data për API QKB

Nga debug-u doli se endpoint-i i saktë është:

```json
POST /api/v1/documents
{"nipt":"L22726202M","doc_type":"simple"}
```

API përgjigjet me `status: 200` dhe `content_type: application/json`, ku PDF-i vjen brenda fushës:

```json
"base64_data": "JVBERi0x..."
```

Ky version e lexon direkt `base64_data`, e kthen në PDF, pastaj e dërgon te parser-i.
Nuk vazhdon më me payload-e të tjera pasi merr sukses.

Vlerat e `doc_type`:

- `simple` = Ekstrakt i Thjeshtë
- `historical` = Ekstrakt Historik
- `rpp` = Çertifikatë RPP

Për test direkt pa Streamlit:

```bat
TESTO_API_DIREKT.cmd L22726202M simple
```

Nëse krijohet PDF në dosje, lidhja me API është në rregull.

---

# FIX API për QKB Parser

Ky është versioni i rregulluar për problemin ku programi "rrotullohej" dhe ngecej gjatë lidhjes me API-n.

## Çfarë u rregullua

- Programi nuk provon më shumë path/payload pa kontroll.
- Fillimisht lexon `/openapi.json` dhe merr path-et reale nga API.
- Nëse API nuk kthen PDF, shfaq debug me: path, status, payload, kohë, përgjigje.
- Ka `timeout` dhe `max_attempts`, që programi të mos mbetet pa fund.
- Fallback path-et janë të fikura me default. Ndizen vetëm nëse do t'i provosh vetë.

## Si ta përdorësh

1. Kliko `NIS_PROGRAMIN.cmd`.
2. Te tab-i **Nga API**, kliko **Lexo /openapi.json**.
3. Shiko çfarë path-i del te `document`.
4. Vendos NIPT-in dhe kliko **Shkarko, parso & ruaj**.

Nëse nuk punon:
- Nëse debug jep `404/405`, path-i është gabim.
- Nëse debug jep `422`, payload-i është gabim.
- Nëse debug jep `TIMEOUT`, API/QKB po vonon ose endpoint-i po ngec.

Në këtë rast, hap `/docs` te API-ja jote, kopjo path-in e saktë te "Merr Dokument POST" dhe vendose te sidebar `Path dokumenti`.


# FIX sipas /docs të API-së

Endpoint-et zyrtare që përdor ky version:

- Health: `GET /health`
- Kërkim: `POST /api/v1/search` ose `GET /api/v1/search`
- Dokument PDF: `POST /api/v1/documents`

Payload për dokument:

```json
{"nipt":"M02516201Q","doc_type":"simple"}
```

Vlerat e `doc_type`:

- `simple` = Ekstrakt i Thjeshtë
- `historical` = Ekstrakt Historik
- `rpp` = Çertifikatë RPP

Nëse Streamlit ngadalësohet, provo `TESTO_API_DIREKT.cmd M02516201Q simple`.
Ky test heq gjithë programin nga mesi dhe kontrollon vetëm API-n.
