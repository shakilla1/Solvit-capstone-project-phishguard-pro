# PhishGuard Pro — Flask Edition

A phishing awareness simulation platform built with Python Flask + SQLite, served in Docker.

## Quick Start

### Option A: Docker (Production)

```bash
# 1. Copy and fill in your env file
cp phishguard-flask/.env.example phishguard-flask/.env
# Edit .env: set MAIL_ENABLED, GMAIL credentials, SECRET keys

# 2. Build and run
docker-compose up --build
```
> App runs at **http://localhost:5000**

---

### Option B: Local Dev (Backend + Frontend separately)

#### Flask Backend

```bash
cd phishguard-flask

# Create virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Copy env file
copy .env.example .env
# Edit .env as needed (MAIL_ENABLED=false for mock mode)

# Run Flask
python run.py
```
> Backend runs at **http://localhost:5000**

#### Vue.js Frontend

```bash
cd Solvit-Africa_Capstone-project-main/vue-app
npm install
npm run dev
```
> Frontend runs at **http://localhost:5173** (proxies /api/* to Flask)

---

## Features

| Feature | Status |
|---|---|
| Admin Registration & Login | ✅ |
| JWT Auth (Access + Refresh tokens) | ✅ |
| Account lockout (5 failed attempts) | ✅ |
| Campaign creation with target users | ✅ |
| Phishing email send (Gmail SMTP) | ✅ |
| Mock email mode (console log) | ✅ |
| Email open tracking (1x1 pixel) | ✅ |
| Click tracking → admin notification | ✅ |
| Credential capture → admin notification | ✅ |
| Victim redirected to awareness page | ✅ |
| Security awareness learning modules | ✅ |
| Quiz with scoring + badges | ✅ |
| Leaderboard | ✅ |
| Campaign analytics dashboard | ✅ |
| 6 pre-seeded phishing templates | ✅ |
| Docker + SQLite (zero extra setup) | ✅ |

---

## Gmail SMTP Setup

1. Enable **2-Factor Authentication** on your Gmail account
2. Go to **Google Account → Security → App Passwords**
3. Create an App Password for "Mail"
4. In `.env`:
   ```
   MAIL_ENABLED=true
   MAIL_USERNAME=your-gmail@gmail.com
   MAIL_PASSWORD=your-16-char-app-password
   MAIL_FROM=your-gmail@gmail.com
   ```

---

## Default Admin Account

On first startup, a default admin is created:
```
Email:    admin@phishguard.com   (override via ADMIN_EMAIL in .env)
Password: Admin@1234             (override via ADMIN_PASSWORD in .env)
```

---

## API Endpoints Summary

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | /api/auth/admin/register | None | Admin registration |
| POST | /api/auth/admin/login | None | Admin login |
| POST | /api/auth/user/login | None | Target user login |
| POST | /api/auth/refresh | None | Refresh JWT |
| POST | /api/auth/logout | JWT | Logout |
| GET | /api/admin/campaigns | Admin | List campaigns |
| POST | /api/admin/campaigns | Admin | Create campaign |
| POST | /api/admin/campaigns/:id/launch | Admin | Launch + send emails |
| GET | /api/track/:token | None | Record click (phishing link) |
| POST | /api/sim/:token/submit | None | Record credentials |
| GET | /api/open/:token | None | Email open pixel |
| GET | /api/admin/analytics | Admin | Dashboard stats |
| GET | /api/user/training/progress | User | Training status |
| POST | /api/user/training/topics/:id/submit | User | Submit quiz |
