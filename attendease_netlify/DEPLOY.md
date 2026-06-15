# How to Deploy AttendEase

Flask apps cannot run on Netlify (Netlify only supports static HTML sites).
Use **Render.com** instead — it's free, easy, and made for Python/Flask apps.

---

## Option 1 — Render.com (Recommended, Free)

### Step 1: Push your code to GitHub

1. Go to https://github.com and create a new repository (e.g. `attendease`)
2. Open a terminal in your project folder and run:

```bash
git init
git add .
git commit -m "first commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/attendease.git
git push -u origin main
```

### Step 2: Deploy on Render

1. Go to https://render.com and sign up (free)
2. Click **New → Web Service**
3. Connect your GitHub account and select the `attendease` repo
4. Fill in these settings:

| Field | Value |
|---|---|
| Name | attendease |
| Environment | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120` |

5. Click **Advanced → Add Environment Variable**
   - Key: `ANTHROPIC_API_KEY`
   - Value: your API key (if you have one)

6. Click **Create Web Service**

Render will build and deploy your app. You'll get a live URL like:
`https://attendease.onrender.com`

> Note: On the free plan, the app sleeps after 15 minutes of inactivity.
> It takes ~30 seconds to wake up on the first visit.

---

## Option 2 — Railway.app (Also Free)

1. Go to https://railway.app and sign up
2. Click **New Project → Deploy from GitHub repo**
3. Select your `attendease` repo
4. Railway auto-detects Python and uses the `Procfile`
5. Go to **Variables** tab and add `ANTHROPIC_API_KEY`
6. Click **Deploy** — you get a live URL instantly

---

## Option 3 — Run Locally (for testing)

```bash
cd attendease
py -m pip install -r requirements.txt
py app.py
```

Open: http://localhost:5000

---

## Demo Credentials

| Role | Email | Password |
|---|---|---|
| Employee | rahul@company.com | pass123 |
| Admin | admin@company.com | admin123 |

---

## Important Notes

- The database (`attendance.db`) is created automatically on first run
- On Render free tier, the DB resets on each deploy (use Render Disk or Railway volume to persist)
- The `ANTHROPIC_API_KEY` env variable is optional — the app has a built-in fallback
