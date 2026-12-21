# Smart Krishi

FastAPI + SQL backend with JWT auth, and a single-file responsive frontend (Tailwind CDN).

## Run the backend
```bash
cd backend
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt                    # installs FastAPI, SQLAlchemy, JWT, etc.
cp .env.example .env                               # then edit JWT_SECRET (long random text), optional MANDI_API_KEY, DEVICE_KEY
uvicorn main:app --reload                          # API at http://localhost:8000 (docs at /docs)
```
## Run the frontend
```bash
cd frontend
python -m http.server 5173                         # open http://localhost:5173
```
To point at a deployed API: in the browser console run `localStorage.api="https://your-api.onrender.com"` and reload.

## Real vs simulated data
- Weather: live from Open-Meteo (free, no key). Shows "unavailable" on failure.
- Mandi: live from data.gov.in Agmarknet; needs MANDI_API_KEY (free). Without it, the app says data is unavailable.
- Irrigation: SIMULATED until an ESP32 posts readings to `POST /api/device/reading` with `{key, user_id, moisture}`; then values are labelled live. Pump control is never claimed as confirmed.
- Login: 5 wrong passwords lock that mobile/email for 15 minutes.
- ESP32: set DEVICE_KEY in `backend/.env`, or readings are rejected.
- Animal buzzer: browser audio + notification; no sensors connected.

## Deploy
Push to GitHub. Backend: Render web service, root `backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, set env vars (use Render PostgreSQL for DATABASE_URL, set CORS_ORIGINS to your frontend URL). Frontend: Vercel, root `frontend`.

## Not built yet
React/Tailwind build setup, password reset, farms table, expense/weather/notification/scheme DB tables, price history charts, expense calendar, pump confirmation channel, full Hindi/Marathi translation of every label.

## Quick start (Windows)
Double-click `start-windows.bat`. It installs packages, starts backend (port 8000) and frontend (port 5173), and opens the app.
`backend/.env` already holds your data.gov.in mandi key. Keep `.env` private: never share it or upload it to GitHub.
