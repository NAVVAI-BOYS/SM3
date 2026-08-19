import json, logging, os, threading, time
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, request, send_from_directory

app = Flask(__name__, static_folder="static")

ADMIN_KEY = os.environ.get("ADMIN_KEY", "")
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
RESEND_FROM = os.environ.get("RESEND_FROM", "S3M Security <onboarding@resend.dev>")
TEAM_EMAIL = os.environ.get("TEAM_EMAIL", "")
LEAD_WEBHOOK_URL = os.environ.get("LEAD_WEBHOOK_URL", "")
DATA_DIR = os.environ.get("DATA_DIR", "data")
LEADS_PATH = os.path.join(DATA_DIR, "leads.jsonl")
BOOKING_URL = os.environ.get("BOOKING_URL", "https://s3msecurity.com/contact/")

# gunicorn owns the log handlers, so adopt them, and also print with flush
# so Render captures the lead line no matter how logging is configured.
gunicorn_logger = logging.getLogger("gunicorn.error")
if gunicorn_logger.handlers:
    app.logger.handlers = gunicorn_logger.handlers
app.logger.setLevel(logging.INFO)

def log_line(line):
    app.logger.info(line)
    print(line, flush=True)

@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Cache-Control"] = "no-cache"
    return resp

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/healthz")
def healthz():
    return jsonify({"ok": True})

@app.route("/api/config")
def config():
    return jsonify({"email": bool(RESEND_API_KEY)})

def store_lead(lead):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LEADS_PATH, "a") as f:
            f.write(json.dumps(lead) + "\n")
    except Exception as e:
        log_line("LEAD-STORE-ERROR %s" % e)

def forward_webhook(lead):
    if not LEAD_WEBHOOK_URL:
        return
    try:
        import requests
        requests.post(LEAD_WEBHOOK_URL, json=lead, timeout=8)
    except Exception as e:
        log_line("LEAD-WEBHOOK-ERROR %s" % e)

def send_emails(lead):
    if not RESEND_API_KEY:
        return
    try:
        import requests
        gate = lead.get("gate", {})
        name = "%s %s" % (gate.get("fn", ""), gate.get("ln", ""))
        cost = lead.get("annualCost")
        cost_line = ("<p><b>Annual cost of standing still, from your own figures:</b> %s</p>" % "{:,}".format(cost)) if cost else ""
        summary = (
            "<div style='font-family:Arial,sans-serif;max-width:560px'>"
            "<h2>Your %s summary</h2>"
            "<p><b>Verdict:</b> %s (weakest area %s, %s of 10)</p>"
            "%s<p><b>Gaps found:</b> %s</p><p><b>Stated goal:</b> %s</p>"
            "<p>This is the summary only. The full report lives in the app: use Download this report there to keep the complete copy.</p>"
            "<p><a href='%s' style='background:#F5821F;color:#111;padding:10px 18px;border-radius:8px;text-decoration:none'>Book the architecture conversation</a></p>"
            "</div>"
        ) % ("The Access Stack Check" if lead.get("lane") == "ent" else "The Managed Access Check",
             lead.get("verdict", ""), lead.get("weakest", ""), lead.get("weakestScore", ""),
             cost_line, lead.get("gaps", ""), lead.get("goal", ""), BOOKING_URL)
        def post(to, subject, html):
            requests.post("https://api.resend.com/emails",
                headers={"Authorization": "Bearer %s" % RESEND_API_KEY, "Content-Type": "application/json"},
                json={"from": RESEND_FROM, "to": [to], "subject": subject, "html": html}, timeout=12)
        post(gate.get("em", ""), "Your S3M check: %s" % lead.get("verdict", ""), summary)
        if TEAM_EMAIL:
            post(TEAM_EMAIL, "New check completed: %s at %s (%s)" % (name, gate.get("co", ""), lead.get("verdict", "")),
                 summary + "<hr><pre style='font-size:12px'>%s</pre>" % json.dumps(lead, indent=1))
    except Exception as e:
        log_line("LEAD-EMAIL-ERROR %s" % e)

@app.route("/api/lead", methods=["POST"])
def lead():
    data = request.get_json(silent=True) or {}
    gate = data.get("gate") or {}
    if not gate.get("em"):
        return jsonify({"ok": False, "error": "email required"}), 400
    data["ts"] = datetime.now(timezone.utc).isoformat()
    log_line("LEAD " + json.dumps(data))
    store_lead(data)
    threading.Thread(target=forward_webhook, args=(data,), daemon=True).start()
    threading.Thread(target=send_emails, args=(data,), daemon=True).start()
    return jsonify({"ok": True})

def check_key():
    return ADMIN_KEY and request.args.get("key") == ADMIN_KEY

def read_leads():
    out = []
    try:
        with open(LEADS_PATH) as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
    except FileNotFoundError:
        pass
    return out

@app.route("/api/leads.json")
def leads_json():
    if not check_key():
        return jsonify({"ok": False}), 401
    return jsonify(read_leads())

@app.route("/api/leads.csv")
def leads_csv():
    if not check_key():
        return jsonify({"ok": False}), 401
    rows = ["ts,lane,first,last,email,company,verdict,weakest,score,gaps,annual_cost,currency,goal"]
    for l in read_leads():
        g = l.get("gate", {})
        rows.append(",".join('"%s"' % str(x).replace('"', "'") for x in [
            l.get("ts",""), l.get("lane",""), g.get("fn",""), g.get("ln",""), g.get("em",""), g.get("co",""),
            l.get("verdict",""), l.get("weakest",""), l.get("weakestScore",""), l.get("gaps",""),
            l.get("annualCost",""), l.get("currency",""), l.get("goal","")]))
    return Response("\n".join(rows), mimetype="text/csv")

@app.route("/admin/leads")
def leads_admin():
    if not check_key():
        return jsonify({"ok": False}), 401
    if request.args.get("format") != "text":
        return jsonify(read_leads())
    out = []
    for l in read_leads():
        g = l.get("gate", {})
        out.append("=" * 60)
        out.append("%s | %s %s <%s> | %s" % (l.get("ts",""), g.get("fn",""), g.get("ln",""), g.get("em",""), g.get("co","")))
        out.append("Lane: %s | Verdict: %s | Weakest: %s (%s) | Gaps: %s | Annual cost: %s %s" % (
            l.get("lane",""), l.get("verdict",""), l.get("weakest",""), l.get("weakestScore",""),
            l.get("gaps",""), l.get("currency",""), l.get("annualCost","")))
        out.append("Goal: %s" % l.get("goal",""))
        for a in l.get("answers", []):
            out.append("  Q: %s" % a.get("q",""))
            if a.get("tapped"): out.append("     tapped: %s" % a["tapped"])
            if a.get("typed"):  out.append("     typed:  %s" % a["typed"])
    return Response("\n".join(out), mimetype="text/plain")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
