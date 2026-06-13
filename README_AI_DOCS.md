# Dokumente AI nga lista QKB

Ky version shton tab-in **Dokumente AI** në Streamlit.

## Çfarë bën

- Zgjedh subjektin nga lista e ekstrakteve të ruajtura.
- Merr automatikisht: NIPT, emër subjekti, kapital, nr. kuotash, ortakë me %, administrator, afat administratori, status, adresë.
- Gjeneron dokument me **template lokal** edhe pa AI key.
- Opsionalisht përdor AI API për ta shkruar dokumentin më bukur.
- Shkarkon dokumentin në **DOCX** dhe **TXT**.

## Dokumentet e përfshira

- Autorizim për QKB
- Vendim riemërim / emërim administratori
- Vendim njohje rezultati dhe shpërndarje fitimi
- Deklaratë / kërkesë me të dhëna subjekti
- Shkresë e lirë nga AI

## Variables për Railway

Minimal:

```text
QKB_API_BASE=https://qkbscrap-production.up.railway.app
DATA_DIR=/data
```

Për OpenAI ose provider OpenAI-compatible:

```text
AI_PROVIDER=openai
AI_MODEL=gpt-4o-mini
OPENAI_API_KEY=vendos_key_ketu
```

Për Claude / Anthropic:

```text
AI_PROVIDER=anthropic
AI_MODEL=claude-3-5-sonnet-latest
ANTHROPIC_API_KEY=vendos_key_ketu
```

Pa këto variables, tab-i punon me template lokal.

## Kujdes

AI nuk duhet të shpikë të dhëna. Prompt-i i vendosur i thotë që të përdorë vetëm të dhënat e ekstraktit dhe, kur mungon një fushë, të vendosë vijë bosh.
