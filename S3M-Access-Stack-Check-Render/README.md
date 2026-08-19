# S3M Access Stack Check, Render deploy

Two lane lead magnet for S3M Security: The Access Stack Check (enterprise) and The Managed Access Check (MSSP). One Flask service serving a single file app, capturing leads three ways so no single point of failure loses one.

## Render settings

| Setting | Value |
| --- | --- |
| Service type | Web Service (never Static Site) |
| Runtime | Python 3 (never Docker) |
| Branch | main |
| Root Directory | leave blank (or the subfolder if nested in a repo) |
| Build Command | pip install -r requirements.txt |
| Start Command | gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60 |
| Health Check Path | /healthz |
| Instance | Free works |

Or push the repo and use the render.yaml Blueprint, which sets all of the above.

## Environment variables

| Key | Needed | Why |
| --- | --- | --- |
| ADMIN_KEY | Yes | Gates the lead views. render.yaml generates one; note it down. |
| RESEND_API_KEY | Optional | Switches real email on. When set, the app tells the reader a summary is on its way, and it is. Unset, the app says nothing was sent, which is also true. |
| RESEND_FROM | Optional | Verified sender, e.g. S3M Security <check@s3msecurity.com>. Needs the domain verified in Resend (DNS DKIM and SPF). |
| TEAM_EMAIL | Optional | Where the internal lead notification goes. |
| LEAD_WEBHOOK_URL | Optional | Forwards each lead as JSON (Zapier, Make, CRM). Never blocks capture on failure. |
| BOOKING_URL | Optional | Defaults to s3msecurity.com/contact. |
| DATA_DIR | Optional | Set to /var/data with a Render disk attached to make the leads file permanent. |

## Deploy

```
git init
git add .
git commit -m "S3M Access Stack Check"
git remote add origin YOUR_REPO_URL
git push -u origin main
```
Then New, Web Service on Render, pick the repo, settings above.

## Reading the leads

Leads land in three places on purpose:
1. A LEAD line in the Render log. This survives on the free plan and is the durable record.
2. data/leads.jsonl on disk. Warning: Render wipes the disk on every deploy unless a disk is attached and DATA_DIR points at it, so treat this as a convenience.
3. Email via Resend, when configured, on a background thread so a slow API never blocks the page.

Views, all gated on ?key=ADMIN_KEY:
| Route | What |
| --- | --- |
| /admin/leads?format=text&key=... | Call prep sheet per lead: identity, verdict, cost, then every question with what was tapped and typed. The view to open before a call. |
| /api/leads.json?key=... | Raw JSON. |
| /api/leads.csv?key=... | Spreadsheet. |

## How the page behaves

On load the page asks /api/config what is switched on. Served with email configured, it says a summary is on its way and the ribbon reads Live build. Served without, it says email is not switched on. Opened as a bare file, it says nothing was sent anywhere and the ribbon reads Demo preview. Same file everywhere, honest in all three places, no edits between them.

## Run locally

```
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

## Before it goes live

- Swap the rebuilt SVG logo in static/index.html for S3M's real logo file
- Set RESEND_FROM to a verified s3msecurity.com sender if email is wanted
- Confirm BOOKING_URL (contact page now; a Calendly later if S3M prefers)
- The three trajectory percentages (15, 35, 55) are stated planning assumptions; replace with real milestones once an engagement produces them
