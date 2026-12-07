# FinSight AI frontend (React + Vite)

Put this folder at `Finsight_ai/frontend/`. Apply `BACKEND_PATCH.md` to `app/api/main.py` first.

## Local
```
# terminal 1 (repo root)
uvicorn app.api.main:app
# terminal 2
cd frontend && npm install && npm run dev      # http://localhost:5173
```
Dev mode proxies /ask, /health, /metrics, /evaluation to http://127.0.0.1:8000, so no env var is needed.

## Railway (two services from the same repo)
1. **API service**: root directory = repo root. Needs `data/` (finsight.duckdb and chroma) to exist on the service, GROQ_API_KEY, SEC_USER_AGENT, and `CORS_ORIGINS=https://<your-frontend>.up.railway.app`.
2. **Frontend service**: root directory = `frontend`, build `npm run build`, start `npm start`. Set `VITE_API_URL=https://<your-api>.up.railway.app` before the build (Vite reads it at build time, so redeploy after changing it).

Routes: `/#/` is the landing page, `/#/app` is the dashboard.
