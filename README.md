# AI-Powered Outreach Automation Tool

 The app imports lead CSVs, enriches missing emails, generates personalized outreach with Claude, lets a human review every email, sends approved messages with SendGrid, and tracks funnel analytics in SQLite.

## What It Does

- Upload leads from CSV.
- Enrich missing emails with Hunter.io when available, or a richer free fallback that guesses domains, creates email candidates, scores confidence, and tags buyer persona.
- Generate concise cold emails using `claude-sonnet-4-20250514`.
- Score and segment leads into Tier 1, Tier 2, Nurture, and Research.
- Recommend next-best actions for sales follow-up.
- Verify email quality with free syntax, domain, and risk checks.
- Generate 3-step follow-up sequences with A/B subject variants.
- Export sales-ready CSV files for CRM import and reporting.
- Review, edit, approve, or reject every draft in Streamlit.
- Send approved emails with SendGrid.
- Track opens, clicks, replies, funnel conversion, and bottlenecks in SQLite.


## Tech Stack

- Python 3.11+
- Streamlit
- Anthropic Python SDK
- SendGrid Python SDK
- Hunter.io REST API, optional
- Free enrichment fallback with domain discovery, confidence scoring, and persona tagging
- Rule-based lead scoring engine
- GTM command-center dashboard
- Workspace selector for different sales reps or campaigns
- CSV exports for HubSpot-style CRM handoff
- SQLite via `sqlite3`
- pandas
- plotly
- python-dotenv

## Setup

```powershell
cd "j:\lead scoring\outreach-tool"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and add your real keys:

```env
ANTHROPIC_API_KEY=your_real_key
SENDGRID_API_KEY=your_real_key
SENDGRID_FROM_EMAIL=verified_sender@yourdomain.com
HUNTER_API_KEY=optional_real_key
APP_BASE_URL=http://localhost:8501
```

Run the app:

```powershell
streamlit run app.py
```

## How To Test With Sample Data

1. Open the app at `http://localhost:8501`.
2. Go to **Upload Leads**.
3. Click **Load Sample CSV**.
4. Click **Import Leads**.
5. Click **Enrich Missing Emails**.
6. Go to **Lead Scoring** and click **Score All Leads**.
7. Click **Verify Emails** to run free email quality checks.
8. Open **GTM Console** to see recommended actions and funnel bottlenecks.
9. Go to **Generate Emails** and generate single emails or 3-step follow-up sequences.
10. Go to **Review & Approve**.
11. Edit any draft, approve three, and reject two.
12. Click **Send All Approved** when SendGrid is configured.
13. Open **Exports** to download scored leads, approved emails, HubSpot contacts, or analytics.
14. Open **Analytics** to see the funnel and performance table.

The app includes safe demo fallbacks. If `ANTHROPIC_API_KEY` is not configured, it creates a deterministic sample email instead of failing. If `HUNTER_API_KEY` is not configured, enrichment uses a free fallback that guesses domains, generates likely work emails, checks whether the domain resolves, assigns confidence, and tags the lead by persona/seniority. SendGrid does not fake external sends; it skips sending until keys are configured.

## CSV Format

Your CSV must include:

```csv
name,company,role,linkedin_url,email
```

Leave `email` blank when enrichment should try to fill it. Hunter is used if configured; otherwise the free fallback generates likely email patterns such as `first.last@company.com`.

## Free Enrichment Fallback

If Hunter is unavailable, the app:

1. Guesses multiple company domains across common TLDs.
2. Selects the first domain that resolves.
3. Generates likely email patterns.
4. Scores confidence based on domain verification and role seniority.
5. Tags the lead as clinical, technical, growth, or general.
6. Tags seniority as executive, leader, or operator.
7. Produces an outreach angle for personalization.
8. Saves the best candidate plus enrichment metadata.

This is useful for demos and portfolio projects. For real campaigns, verify guessed emails before sending because pattern-based enrichment is less accurate than paid data providers.

## Metrics Tracked

- Leads imported
- Lead score and segment
- Emails generated
- Emails approved
- Emails rejected
- Emails sent
- Open rate
- Click rate
- Reply rate
- Funnel: Leads -> Generated -> Approved -> Sent -> Opened -> Replied

## GTM Console

The GTM Console is the operating dashboard for the project. It shows:

- Total leads and Tier 1 leads
- Average lead score
- Sent and replied counts
- Recommended next actions
- Funnel bottleneck insights
- Segment distribution
- Top prioritized leads for sales follow-up

## People-Ready Features

The app now supports realistic team workflows:

- **Workspace / Sales Rep:** use the sidebar field to separate campaigns or reps.
- **Email verification:** checks syntax, risky role accounts, disposable domains, and whether the domain resolves.
- **Follow-up sequences:** creates Day 1, Day 3, and Day 7 drafts for each lead.
- **A/B testing:** stores a second subject-line variant for each sequence email.
- **CRM export:** downloads a HubSpot-style contacts CSV.
- **Reporting export:** downloads scored leads, approved emails, and funnel metrics.

## Tracking

The sender adds a simple open-tracking pixel:

```text
/?track=open&email_id=EMAIL_ID
```

Click tracking can be logged with:

```text
/?track=click&email_id=EMAIL_ID
```

For local demos, you can paste one of those URLs into the browser after replacing `EMAIL_ID` with a real sent email ID.

## Results

Add real campaign results here after running live outreach:

- Open rate:
- Click rate:
- Reply rate:
- Positive replies:
