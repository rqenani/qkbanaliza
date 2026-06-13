# QKB Parser + API - Railway Deploy

Ky version është gati për Railway.

## Start command
Railway lexon `railway.json` dhe nis:

```bash
bash start.sh
```

`start.sh` e nis Streamlit në host `0.0.0.0` dhe në portin që jep Railway përmes `PORT`.

## Variables të rekomanduara në Railway

- `QKB_API_BASE` = `https://qkbscrap-production.up.railway.app`
- `DATA_DIR` = `/data` nëse vendos Railway Volume për ruajtje të përhershme të databazës SQLite.

Pa volume, programi punon, por `qkb.db` mund të humbasë pas redeploy.

## Deploy

1. Krijo repo në GitHub dhe ngarko të gjitha këto file.
2. Railway → New Project → Deploy from GitHub Repo.
3. Zgjidh repo-n.
4. Te Variables shto `QKB_API_BASE`.
5. Për ruajtje të përhershme, shto Volume dhe montoje te `/data`, pastaj shto `DATA_DIR=/data`.
