"""The 8-agent team. Rule-based: no AI model or API key is needed.
Run by the app (button) and by GitHub Actions (daily)."""
import json, os, smtplib, sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from email.message import EmailMessage

DB = "hr.db"
TABLES = ["employees", "attendance", "leaves", "candidates"]
HEADER = ["Timestamp", "Agent Name", "Task Performed", "Output Status"]


def rows(sql, args=()):
    with closing(sqlite3.connect(DB)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args)]


def open_candidates():
    return rows("SELECT * FROM candidates WHERE stage NOT IN ('Hired','Rejected')")


def lead_researcher():
    found = rows("SELECT client, position, COUNT(*) n FROM candidates GROUP BY client, position")
    return "OK", [f"{r['client']} / {r['position']}: {r['n']} candidate(s)" for r in found]


def content_writer():
    return "OK", [f"Draft for {c['name']}: Hello {c['name']}, your application for {c['position']} "
                  f"is at the {c['stage']} stage. We will update you soon." for c in open_candidates()]


def performance_analyst():
    marks = rows("SELECT status FROM attendance WHERE day=?", (date.today().isoformat(),))
    working = sum(m["status"] in ("Present", "Remote") for m in marks)
    out = [f"Attendance today: {working}/{len(marks)} working" if marks else "Attendance not marked today"]
    stages = [c["stage"] for c in open_candidates()]
    if stages:
        out.append(f"Bottleneck stage: {max(set(stages), key=stages.count)}")
    return ("OK" if marks else "Needs attention"), out


def campaign_builder():
    jobs = sorted({(c["position"] or "Unspecified", c["client"] or "Unspecified") for c in open_candidates()})
    return "OK", [f"{p} at {c}: week 1 job post, week 2 direct outreach, week 3 follow-up" for p, c in jobs]


def technical_auditor():
    with closing(sqlite3.connect(DB)) as con, con:
        fixed = con.execute("UPDATE employees SET email=lower(trim(email)) "
                            "WHERE email<>lower(trim(email))").rowcount
    issues = [f"Missing data: {r['name']}" for r in rows(
        "SELECT name FROM employees WHERE COALESCE(email,'')='' OR COALESCE(role,'')='' OR salary IS NULL")]
    issues += [f"Duplicate email: {r['email']}" for r in rows(
        "SELECT email FROM employees WHERE email<>'' GROUP BY email HAVING COUNT(*)>1")]
    return ("Needs attention" if issues else "OK"), [f"Emails cleaned: {fixed}"] + issues


def support_triage():
    out, urgent = [], False
    for r in rows("SELECT e.name, l.start FROM leaves l JOIN employees e ON e.id=l.emp_id "
                  "WHERE l.status='Pending' ORDER BY l.start"):
        high = (date.fromisoformat(r["start"]) - date.today()).days <= 7
        urgent = urgent or high
        out.append(f"{'HIGH' if high else 'Normal'}: review leave for {r['name']} starting {r['start']}")
    return ("Needs attention" if urgent else "OK"), out


def outbound_strategist():
    clients = sorted({c["client"] for c in rows("SELECT client FROM candidates") if c["client"]})
    out = [f"Target account: {c}" for c in clients]
    out += [f"Profile: {c['name']} | {c['position']} | {c['stage']}" for c in open_candidates()]
    return "OK", out


AGENTS = [
    ("Lead Researcher", "Summarised demand by client", lead_researcher),
    ("Content Writer", "Drafted candidate messages", content_writer),
    ("Performance Analyst", "Checked attendance and bottlenecks", performance_analyst),
    ("Campaign Builder", "Planned outreach", campaign_builder),
    ("Technical Auditor", "Audited employee data", technical_auditor),
    ("Support Triage", "Prioritised leave requests", support_triage),
    ("Outbound Strategist", "Built accounts and profiles", outbound_strategist),
]


def sheet():
    """Returns the Google Sheet, or None if it is not configured."""
    if not (os.getenv("GOOGLE_CREDENTIALS") and os.getenv("SHEET_ID")):
        return None
    import gspread
    creds = json.loads(os.environ["GOOGLE_CREDENTIALS"])
    return gspread.service_account_from_dict(creds).open_by_key(os.environ["SHEET_ID"])


def tab(book, title):
    for ws in book.worksheets():
        if ws.title == title:
            return ws
    return book.add_worksheet(title, rows=1000, cols=10)


def push(book):
    """Copy the HR tables to the Google Sheet."""
    for name in TABLES:
        with closing(sqlite3.connect(DB)) as con:
            cur = con.execute(f"SELECT * FROM {name}")
            values = [[d[0] for d in cur.description]]
            values += [["" if v is None else v for v in r] for r in cur]
        ws = tab(book, name)
        ws.clear()
        ws.update(values=values, range_name="A1")


def pull(book):
    """Load the HR tables from the Google Sheet, where they exist."""
    saved = {ws.title: ws for ws in book.worksheets()}
    with closing(sqlite3.connect(DB)) as con, con:
        for name in TABLES:
            if name in saved:
                data = saved[name].get_all_records()
                con.execute(f"DELETE FROM {name}")
                for r in data:
                    marks = ",".join("?" * len(r))
                    con.execute(f"INSERT INTO {name} ({','.join(r)}) VALUES ({marks})",
                                [None if v == "" else v for v in r.values()])


def send_email(text):
    user, password = os.getenv("EMAIL_ADDRESS"), os.getenv("EMAIL_APP_PASSWORD")
    if not (user and password):
        return False
    msg = EmailMessage()
    msg["Subject"] = f"HR Agency daily report {date.today()}"
    msg["From"], msg["To"] = user, os.getenv("REPORT_TO") or user
    msg.set_content(text)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(user, password)
        server.send_message(msg)
    return True


def run_team():
    """Project Manager: run and audit the 7 agents, log the results and email a summary."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    log, report = [], []
    for name, task, work in AGENTS:
        try:
            status, out = work()
        except Exception as error:
            status, out = "Failed", [str(error)]
        log.append([now, name, task, status])
        report.append(f"{name} [{status}]\n" + "\n".join(f"  - {o}" for o in out or ["Nothing to do"]))
    bad = sum(r[3] != "OK" for r in log)
    log.append([now, "Project Manager", "Audited 7 agents", "OK" if not bad else f"{bad} need attention"])
    text = "\n\n".join([f"Daily status: {7 - bad}/7 agents OK"] + report)
    book = sheet()
    if book:
        ws = tab(book, "Agent Log")
        if not ws.acell("A1").value:
            ws.append_row(HEADER)
        ws.append_rows(log)
    return log, text, bool(book), send_email(text)
