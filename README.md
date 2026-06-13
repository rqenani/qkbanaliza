# Parser i ekstrakteve të QKB

Mjet që lexon PDF-të e QKB (Qendra Kombëtare e Biznesit), nxjerr të dhënat në
mënyrë të strukturuar, i shfaq në tabelë dhe i ruan në një databazë SQLite.

Tipi i dokumentit **zbulohet vetvetiu**. Mbështeten:

1. **Ekstrakt i Thjeshtë i Regjistrit Tregtar** — NUIS, emër, formë ligjore,
   data e regjistrimit/themelimit, adresë, **kapital**, kuota, objekt aktiviteti,
   **administratorë** (me afat), **ortakë** (me vlerë kapitali, pjesë, përqindje),
   vende të tjera aktiviteti, emër tregtar/email/telefon, statusi.
2. **Aplikim për ndryshim të të dhënave të pronarit përfitues** — subjekti,
   aplikanti dhe pronarët përfitues (NID, gjini, përqindje, statusi: i ri /
   i ndryshuar / largohet).

Tipe të tjera ekstraktesh (p.sh. Ekstrakt Historik, Çertifikatë RPP) shtohen
lehtë — mjafton një shembull.

## Çfarë nxjerr

Për çdo PDF:
- **Subjekti raportues:** NUIS, emri, forma ligjore, administratori, telefon, email, adresë
- **Aplikanti:** lloji i dokumentit, NID, emër/atësi/mbiemër, datëlindje, telefon, email, adresë
- **Pronarët përfitues** (një ose disa), me:
  - identifikim: NID, emër, atësi, mbiemër, **gjini** (zbulohet nga kutiza ✓), shtetësi, datëlindje
  - adresë rezidence: prefekturë, njësi bashkiake, bashki, qytet, rrugë, kod zip
  - pronësi: lloji i pronësisë, lloji i kontrollit, data e përcaktimit, **% e pronësisë**
  - **statusi**: `I RI`, `I NDRYSHUAR` ose `LARGOHET`
- Nënshkruesi dhe data e nënshkrimit; lista e dokumenteve të bashkëngjitura.

## Skedarët

| Skedari          | Përshkrimi                                              |
|------------------|---------------------------------------------------------|
| `qkb_parser.py`  | Motori i leximit/parser-it të PDF-së                    |
| `database.py`    | Databaza SQLite (krijim, ruajtje, kërkim) — `qkb.db`    |
| `app.py`         | Ndërfaqja web (ngarkim → tabelë → ruajtje → eksport)    |
| `cli.py`         | Përpunim me shumicë nga linja e komandës                |
| `requirements.txt` | Bibliotekat e nevojshme                               |

## Instalimi (një herë)

Duhet **Python 3.10+**. Hapni terminalin në dosjen e projektit:

```bash
pip install -r requirements.txt
```

## Përdorimi

### 1) Ndërfaqja web (rekomanduar)

```bash
streamlit run app.py
```

Hapet në shfletues. Tërhiqni një ose disa PDF, të dhënat shfaqen në tabelë dhe
ruhen automatikisht në `qkb.db`. Te tab-et "Subjektet" dhe "Pronarët përfitues"
shihni gjithçka të ruajtur dhe e shkarkoni si **Excel** ose **CSV**.
Nëse ngarkoni të njëjtin file dy herë, **nuk dyfishohet** (kontroll me hash).

### 2) Linja e komandës (për shumë file njëherësh)

```bash
python cli.py skedari.pdf                    # një file
python cli.py /rruga/drejt/dosjes            # të gjitha PDF-të e dosjes
python cli.py /rruga/drejt/dosjes --excel pronaret.xlsx
python cli.py skedari.pdf --json             # vetëm shfaq JSON, pa ruajtur
```

### 3) Nga kodi (Python)

```python
from qkb_parser import parse_pdf
import database as db

doc = parse_pdf("skedari.pdf")
db.save_document(doc, "skedari.pdf", open("skedari.pdf", "rb").read())
print(doc.subject.name, len(doc.beneficial_owners))
```

## Databaza

`qkb.db` është SQLite standard me dy tabela: `documents` dhe `beneficial_owners`
(të lidhura me `document_id`). Mund ta hapni me çdo mjet SQLite, ose ta lidhni me
Excel/Power BI. Shembull pyetjeje — të gjithë pronarët me ≥25% pronësi:

```sql
SELECT d.nuis, d.subject_name, b.full_name, b.ownership_pct, b.status
FROM beneficial_owners b
JOIN documents d ON d.id = b.document_id
WHERE CAST(b.ownership_pct AS REAL) >= 25;
```

## Shënime për saktësinë

- **Gjinia** nuk është tekst në PDF — është kutizë e shenjuar grafikisht. Parser-i
  e zbulon duke parë cila kutizë ka shenjën ✓. Funksionon në shembullin e testuar;
  nëse ndonjë PDF e ka ndryshe, njoftomë.
- Disa fusha mund të dalin bosh nëse mungojnë në dokument (p.sh. pronari që largohet
  zakonisht nuk ka të dhëna pronësie) — kjo është e pritshme.
- Parser-i është testuar në strukturën e dokumentit shembull. Tipe të tjera
  ekstraktesh të QKB (p.sh. ekstrakt historik, regjistrim fillestar) kanë strukturë
  tjetër; mund t'i shtoj kur të kem shembuj.
