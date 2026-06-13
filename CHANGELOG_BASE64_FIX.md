# Ndryshimi kryesor

- U shtua leximi i fushës `base64_data` nga JSON-i i API-së.
- U shtua edhe `base64Data`, `pdf_data`, `pdfData` si fallback.
- Meta në UI fsheh base64-in shumë të gjatë që të mos rëndojë Streamlit.
- `TESTO_API_DIREKT.py` tani ruan PDF edhe kur API përgjigjet me JSON + base64_data.
