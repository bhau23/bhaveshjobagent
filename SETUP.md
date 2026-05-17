# 🛠️ SETUP GUIDE — AI Job Hunter Agent

Step-by-step instructions to get everything running on Windows.

---

## Prerequisites

- **Python 3.11+** installed ([python.org/downloads](https://www.python.org/downloads/))
- **Git** installed (optional, for version control)
- A Google account
- A Telegram account

---

## Step 1: Install Python Dependencies

Open PowerShell/Terminal in the project folder:

```powershell
cd d:\bhaveshjobagent
pip install -r requirements.txt
```

Verify installation:
```powershell
python -c "import google.generativeai; import gspread; import pydantic; print('All good!')"
```

---

## Step 2: Google AI Studio API Key (Gemini Flash — FREE)

This gives you **free** access to Gemini 2.0 Flash (1,500 requests/day).

1. Go to [Google AI Studio](https://aistudio.google.com/)
2. Sign in with your Google account
3. Click **"Get API key"** in the left sidebar
4. Click **"Create API key"**
5. Select a Google Cloud project (or create one — it's free)
6. Copy the API key

Add to your `.env`:
```
GEMINI_API_KEY=AIzaSyXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
```

---

## Step 3: Google Cloud Project + Vertex AI (Gemini Pro — $300 Free Credits)

This enables Gemini 2.5 Pro for email generation. Google gives **$300 free credits** to new accounts.

### 3a. Create a GCP Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click **"Select a project"** → **"New Project"**
3. Name it: `job-hunter-agent`
4. Click **Create**
5. Note the **Project ID** (e.g., `job-hunter-agent-123456`)

### 3b. Enable Billing

1. Go to [Billing](https://console.cloud.google.com/billing)
2. Click **"Link a billing account"**
3. Add a credit/debit card (you won't be charged — $300 free credits activate automatically)
4. Verify the **$300 free trial** banner appears

### 3c. Enable Vertex AI API

1. Go to [Vertex AI API](https://console.cloud.google.com/apis/library/aiplatform.googleapis.com)
2. Make sure your project is selected
3. Click **"Enable"**

### 3d. Enable Generative AI API

1. Go to [Generative Language API](https://console.cloud.google.com/apis/library/generativelanguage.googleapis.com)
2. Click **"Enable"**

Add to your `.env`:
```
GOOGLE_CLOUD_PROJECT=job-hunter-agent-123456
GOOGLE_CLOUD_LOCATION=us-central1
```

> **Note**: The current implementation uses the `google-generativeai` SDK for both Flash and Pro models via the same API key. Vertex AI setup is future-proofing for when you need higher rate limits.

---

## Step 4: SerpAPI Key (Google Jobs Search)

SerpAPI gives **100 free searches/month** on their basic plan.

1. Go to [SerpAPI](https://serpapi.com/)
2. Click **"Register"** → sign up with email/Google
3. After signup, go to [Dashboard](https://serpapi.com/dashboard)
4. Copy your **API Key** from the dashboard

Add to your `.env`:
```
SERPAPI_KEY=XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
```

---

## Step 5: Google Sheets Service Account

### 5a. Create Service Account

1. Go to [IAM & Admin → Service Accounts](https://console.cloud.google.com/iam-admin/serviceaccounts)
2. Make sure your `job-hunter-agent` project is selected
3. Click **"+ Create Service Account"**
4. Name: `job-hunter-sheets`
5. Click **"Create and Continue"**
6. Skip the role assignment (click **"Done"**)

### 5b. Create Key

1. Click on the service account you just created
2. Go to **"Keys"** tab
3. Click **"Add Key"** → **"Create new key"**
4. Choose **JSON** format
5. Click **"Create"** — a JSON file will download
6. **Move this file** to: `d:\bhaveshjobagent\config\service_account.json`

### 5c. Create the Google Sheet

1. Go to [Google Sheets](https://sheets.google.com/)
2. Create a **new blank spreadsheet**
3. Name it: **"AI Job Hunter"**
4. Copy the Sheet ID from the URL:
   ```
   https://docs.google.com/spreadsheets/d/THIS_IS_THE_SHEET_ID/edit
   ```

### 5d. Share the Sheet

1. Click **"Share"** on the spreadsheet
2. Paste the **service account email** (looks like `job-hunter-sheets@job-hunter-agent-123456.iam.gserviceaccount.com`)
   - Find this email in the JSON file under `"client_email"`
3. Give it **"Editor"** access
4. Click **"Send"** (uncheck "Notify people")

Add to your `.env`:
```
GOOGLE_SHEETS_CREDENTIALS_PATH=config/service_account.json
GOOGLE_SHEET_ID=YOUR_SHEET_ID_HERE
```

---

## Step 6: Telegram Bot

### 6a. Create the Bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Name it: `Job Hunter Bot`
4. Username: `bhavesh_jobhunter_bot` (or anything unique)
5. BotFather will give you a **token** like:
   ```
   123456789:ABCdefGHIjklMNOpqrsTUVwxyz
   ```

### 6b. Get Your Chat ID

1. Send any message to your new bot (e.g., "hello")
2. Open this URL in your browser (replace YOUR_TOKEN):
   ```
   https://api.telegram.org/botYOUR_TOKEN/getUpdates
   ```
3. Look for `"chat":{"id":YOUR_CHAT_ID}` in the response
4. The number (e.g., `987654321`) is your chat ID

Add to your `.env`:
```
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=987654321
```

---

## Step 7: Hunter.io (OPTIONAL — Email Enrichment)

Free tier gives **25 searches/month**. Skip this if you don't need recruiter emails.

1. Go to [Hunter.io](https://hunter.io/)
2. Sign up for a free account
3. Go to [API](https://hunter.io/api-keys)
4. Copy your API key

Add to your `.env`:
```
HUNTER_API_KEY=your_hunter_api_key_here
```

---

## Step 8: Verify Your .env File

Your complete `.env` should look like this:

```env
GEMINI_API_KEY=AIzaSyXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
GOOGLE_CLOUD_PROJECT=job-hunter-agent-123456
GOOGLE_CLOUD_LOCATION=us-central1
SERPAPI_KEY=XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
HUNTER_API_KEY=your_hunter_key_or_leave_empty
GOOGLE_SHEETS_CREDENTIALS_PATH=config/service_account.json
GOOGLE_SHEET_ID=YOUR_SHEET_ID
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=987654321
SCRAPEGRAPH_API_KEY=
```

---

## Step 9: Test Run (No API Credits)

Run the test to verify everything works:

```powershell
python test_run.py
```

Expected output:
- ✅ 7 mock jobs created
- ✅ Parser correctly filters TCS (blocked company), Senior roles, old postings
- ✅ Matcher scores remaining jobs (mocked)
- ✅ Writer generates emails (mocked)
- ✅ Backup saved to `data/backup_YYYY-MM-DD.json`

---

## Step 10: First Real Run

```powershell
python main.py
```

This will:
1. Query SerpAPI + company ATS boards for real jobs
2. Filter and normalize results
3. Score each job with Gemini Flash
4. Look up HR emails via Hunter.io
5. Generate cold emails with Gemini Pro
6. Write to Google Sheets + send Telegram notification

---

## Step 11: Schedule Daily Runs (Windows Task Scheduler)

### Click-by-Click Instructions:

1. Press **Win + R**, type `taskschd.msc`, press Enter
2. In Task Scheduler, click **"Create Basic Task..."** (right panel)
3. **Name**: `AI Job Hunter`
4. **Description**: `Daily job discovery and scoring pipeline`
5. Click **Next**

6. **Trigger**: Select **"Daily"** → click **Next**
7. **Start time**: `8:00:00 AM`
8. **Recur every**: `1` days
9. Click **Next**

10. **Action**: Select **"Start a program"** → click **Next**
11. **Program/script**: `python`
12. **Add arguments**: `d:\bhaveshjobagent\main.py`
13. **Start in**: `d:\bhaveshjobagent`
14. Click **Next** → **Finish**

### Advanced Settings (Recommended):

1. Find your task in the Task Scheduler Library
2. Right-click → **Properties**
3. Under **General** tab:
   - Check **"Run whether user is logged on or not"**
   - Check **"Run with highest privileges"**
4. Under **Settings** tab:
   - Check **"Allow task to be run on demand"**
   - Set **"Stop the task if it runs longer than"**: `30 minutes`
   - Check **"If the running task does not end when requested, force it to stop"**
5. Click **OK** (enter your Windows password if prompted)

### Test the Schedule:

Right-click the task → **"Run"** to verify it works from the scheduler.

---

## Troubleshooting

### "No jobs discovered"
- Check SERPAPI_KEY is valid
- Check internet connection
- Try running just the Scout: `python -c "import asyncio; from agents.scout import run_scout; print(len(asyncio.run(run_scout())))"`

### "Google Sheets write failed"
- Verify service account JSON exists at the configured path
- Verify the sheet is shared with the service account email
- Check Sheet ID is correct

### "Telegram notification not sent"
- Verify bot token by visiting: `https://api.telegram.org/botYOUR_TOKEN/getMe`
- Verify chat ID by sending a message to the bot first
- Check that you've messaged the bot at least once (bots can't initiate)

### "Gemini API rate limit"
- Flash free tier: 1,500 requests/day, 15 RPM
- The pipeline has built-in rate limiting and retries
- If you consistently hit limits, reduce the number of jobs sent to Matcher

### Logs
All detailed logs are saved to: `logs/daily_YYYY-MM-DD.log`

---

## Updating the System

### Add new target companies:
Edit `config/target_companies.json` and add entries to the `companies` array.

### Adjust scoring:
Edit the prompt in `agents/matcher.py` to change the scoring rubric.

### Change salary preferences:
Edit `config/settings.py` — update `TARGET_ROLES`, blocklists, and thresholds.

### Update resume:
Edit `config/resume_profile.json` with new skills, projects, or experience.
