# deploy.md — Free-tier deploy of a Python/FastAPI app (Render)

## Goal
Take a FastAPI app live on a free tier with env vars set in the dashboard and a health check.

## Steps
1. **Add `render.yaml`** (Blueprint — Render auto-deploys from your GitHub repo):
   ```yaml
   services:
     - type: web
       name: myapp
       runtime: python
       plan: free
       buildCommand: pip install -r requirements.txt
       startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
       envVars:
         - key: APP_ENV
           value: production
   ```
   `$PORT` is injected by Render on the free plan — never hardcode 8000 in production.
2. **Push** the `render.yaml` to GitHub. In Render dashboard: New > Blueprint, pick the repo.
3. **Set env vars in the dashboard** (Render > app > Environment), never in code:
   - `DATABASE_URL`, `API_KEY`, `TELEGRAM_BOT_TOKEN`, etc.
   - Paste **secret values in the secret field** so they don't show in logs.
4. **Add a health check endpoint**:
   ```python
   @app.get("/health")
   def health():
       return {"status": "ok"}
   ```
   Point Render's health check path to `/health` in the dashboard.
5. **Verify the live URL**:
   ```bash
   curl -s https://<your-app>.onrender.com/health
   ```
   Expect `{"status":"ok"}`.

## Gotchas
- **Never put secrets in code or commit `.env`** — add `.env` to `.gitignore`, set real values in the dashboard.
- Free instances sleep after ~15 min idle; the first request after sleep is slow.
- Render requires a `requirements.txt` or `runtime.txt`; missing = build fails.
- 512 MB RAM on free — keep models small or use a remote DB.
- If the build fails, read the build log (it prints the exact command and traceback).
