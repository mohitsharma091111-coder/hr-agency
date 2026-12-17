import hmac
import os
import sqlite3
from contextlib import closing
from datetime import date

import pandas as pd
import streamlit as st

import agents
from agents import DB
from app_db import SCHEMA
st.set_page_config(page_title="HR Agency Portal", page_icon="🗂️", layout="wide")


# Sample data: replace from the app (Employees page) or edit here before first run.
EMPLOYEES = [
    ("Anna Ozola", "Managing Director", "anna@example.com", "2021-03-01", 4200),
    ("Mark Berzins", "HR Manager", "mark@example.com", "2021-06-15", 3200),
    ("Priya Sharma", "Senior Recruiter", "priya@example.com", "2022-01-10", 2800),
    ("John Carter", "Recruiter", "john@example.com", "2023-04-03", 2200),
    ("Elena Petrova", "Recruiter", "elena@example.com", "2023-09-18", 2200),
    ("David Kim", "Account Manager", "david@example.com", "2022-07-25", 2600),
    ("Sara Liepa", "Payroll Specialist", "sara@example.com", "2024-02-12", 2300),
    ("Omar Hassan", "Office Administrator", "omar@example.com", "2025-05-05", 1800),
]
STAGES = ["Applied", "Screening", "Interview", "Offer", "Hired", "Rejected"]


def run(sql, args=()):
    with closing(sqlite3.connect(DB)) as con, con:
        con.execute(sql, args)
    st.session_state.changed = True


def query(sql, args=()):
    with closing(sqlite3.connect(DB)) as con:
        return pd.read_sql_query(sql, con, params=args)


def init_db():
    fresh = not os.path.exists(DB)
    with closing(sqlite3.connect(DB)) as con, con:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO employees(name,role,email,joined,salary) VALUES(?,?,?,?,?)",
                EMPLOYEES)
    if fresh:
        try:
            book = agents.sheet()
            if book:
                agents.pull(book)
        except Exception as error:
            os.remove(DB)
            st.error(f"Could not read the Google Sheet: {error}")
            st.stop()


def load_secrets():
    for key in ("GOOGLE_CREDENTIALS", "SHEET_ID", "EMAIL_ADDRESS", "EMAIL_APP_PASSWORD", "REPORT_TO"):
        try:
            os.environ[key] = str(st.secrets[key])
        except (KeyError, FileNotFoundError):
            pass


def sync():
    if st.session_state.get("changed"):
        try:
            book = agents.sheet()
            if book:
                agents.push(book)
            st.session_state.changed = False
        except Exception as error:
            st.warning(f"Saved in the app, but not to Google Sheets: {error}")


def ai_team():
    st.title("Agent Team")
    st.caption("The Project Manager runs and audits the other 7 agents.")
    if st.button("Run all agents now"):
        try:
            log, text, logged, sent = agents.run_team()
        except Exception as error:
            st.error(f"Run failed: {error}")
            return
        st.session_state.changed = True
        st.session_state.report = (log, text, logged, sent)
    if "report" in st.session_state:
        log, text, logged, sent = st.session_state.report
        st.dataframe(pd.DataFrame(log, columns=agents.HEADER), hide_index=True)
        st.write(f"Google Sheet: {'logged' if logged else 'not set up'}. Email: {'sent' if sent else 'not set up'}.")
        st.text(text)


def login():
    """The app holds salaries, so it stays locked until a password is set."""
    try:
        password = st.secrets["APP_PASSWORD"]
    except (KeyError, FileNotFoundError):
        st.error('Set APP_PASSWORD in Streamlit secrets, for example: APP_PASSWORD = "your-password"')
        st.stop()
    if st.session_state.get("ok"):
        return
    st.title("HR Agency Portal")
    typed = st.text_input("Password", type="password")
    if st.button("Log in"):
        if hmac.compare_digest(typed.encode(), str(password).encode()):
            st.session_state.ok = True
            st.rerun()
        st.error("Wrong password. Try again.")
    st.stop()


def employee_names():
    df = query("SELECT id, name FROM employees ORDER BY name")
    return dict(zip(df["id"].tolist(), df["name"].tolist()))


def dashboard():
    st.title("Dashboard")
    emp = query("SELECT * FROM employees")
    today = date.today().isoformat()
    present = query("SELECT COUNT(*) n FROM attendance WHERE day=? AND status IN ('Present','Remote')", (today,)).n[0]
    pending = query("SELECT COUNT(*) n FROM leaves WHERE status='Pending'").n[0]
    active = query("SELECT COUNT(*) n FROM candidates WHERE stage NOT IN ('Hired','Rejected')").n[0]
    a, b, c, d = st.columns(4)
    a.metric("Employees", len(emp))
    b.metric("Working today", int(present))
    c.metric("Leave requests waiting", int(pending))
    d.metric("Active candidates", int(active))
    st.subheader("Team")
    st.dataframe(emp[["name", "role", "email", "joined"]], hide_index=True)


def employees():
    st.title("Employees")
    df = query("SELECT * FROM employees")
    st.caption("Edit cells, add a row at the bottom, or select rows and delete. Then save.")
    edited = st.data_editor(df, num_rows="dynamic", hide_index=True, disabled=["id"],
                            column_config={"salary": st.column_config.NumberColumn("salary (EUR/month)", min_value=0)})
    if st.button("Save changes"):
        if edited["name"].fillna("").str.strip().eq("").any():
            st.error("Every employee needs a name.")
            return
        with closing(sqlite3.connect(DB)) as con, con:
            con.execute("DELETE FROM employees")
            for r in edited.astype(object).where(edited.notna(), None).to_dict("records"):
                con.execute("INSERT INTO employees VALUES(?,?,?,?,?,?)",
                            (r["id"], r["name"], r["role"], r["email"], r["joined"], r["salary"]))
        st.session_state.changed = True
        st.success("Changes saved.")


def attendance():
    st.title("Attendance")
    day = st.date_input("Date", date.today()).isoformat()
    options = ["Present", "Remote", "Leave", "Absent"]
    saved = query("SELECT emp_id, status FROM attendance WHERE day=?", (day,))
    saved = dict(zip(saved.emp_id, saved.status))
    with st.form("attendance"):
        picks = {i: st.radio(n, options, index=options.index(saved.get(i, "Present")),
                             horizontal=True, key=f"{day}-{i}")
                 for i, n in employee_names().items()}
        if st.form_submit_button("Save attendance"):
            for i, status in picks.items():
                run("INSERT OR REPLACE INTO attendance VALUES(?,?,?)", (day, i, status))
            st.success("Attendance saved.")
    log = query("SELECT a.day, e.name, a.status FROM attendance a JOIN employees e ON e.id=a.emp_id ORDER BY a.day DESC, e.name")
    st.download_button("Download attendance CSV", log.to_csv(index=False), "attendance.csv")


def leave():
    st.title("Leave requests")
    names = employee_names()
    with st.form("leave", clear_on_submit=True):
        who = st.selectbox("Employee", list(names), format_func=names.get)
        start = st.date_input("First day", date.today())
        finish = st.date_input("Last day", date.today())
        reason = st.text_input("Reason")
        if st.form_submit_button("Send request"):
            if who is None or finish < start:
                st.error("Choose an employee, and a last day on or after the first day.")
            else:
                run("INSERT INTO leaves(emp_id,start,finish,reason,status) VALUES(?,?,?,?,'Pending')",
                    (who, start.isoformat(), finish.isoformat(), reason))
                st.success("Request sent.")
    df = query("SELECT l.id, e.name, l.start, l.finish, l.reason, l.status FROM leaves l JOIN employees e ON e.id=l.emp_id ORDER BY l.id DESC")
    st.dataframe(df, hide_index=True)
    waiting = df[df.status == "Pending"]
    if not waiting.empty:
        labels = {int(r.id): f"{r['name']}: {r.start} to {r.finish}" for _, r in waiting.iterrows()}
        pick = st.selectbox("Pending request", list(labels), format_func=labels.get)
        a, b = st.columns(2)
        for col, text, status in ((a, "Approve", "Approved"), (b, "Reject", "Rejected")):
            if col.button(text):
                run("UPDATE leaves SET status=? WHERE id=?", (status, pick))
                sync()
                st.rerun()


def recruitment():
    st.title("Recruitment")
    with st.form("candidate", clear_on_submit=True):
        name = st.text_input("Candidate name")
        position = st.text_input("Position")
        client = st.text_input("Client company")
        recruiter = st.selectbox("Recruiter", list(employee_names().values()))
        if st.form_submit_button("Add candidate"):
            if name.strip():
                run("INSERT INTO candidates(name,position,client,stage,recruiter) VALUES(?,?,?,?,?)",
                    (name.strip(), position, client, "Applied", recruiter))
                st.success("Candidate added.")
            else:
                st.error("Enter the candidate's name.")
    df = query("SELECT * FROM candidates ORDER BY id DESC")
    if df.empty:
        st.info("No candidates yet. Add the first one above.")
        return
    st.dataframe(df, hide_index=True)
    labels = dict(zip(df.id.tolist(), df.name.tolist()))
    who = st.selectbox("Candidate to update", list(labels), format_func=lambda i: f"{labels[i]} (#{i})")
    stage = st.selectbox("New stage", STAGES)
    if st.button("Update stage"):
        run("UPDATE candidates SET stage=? WHERE id=?", (stage, who))
        sync()
        st.rerun()


def payroll():
    st.title("Payroll")
    df = query("SELECT name, role, salary FROM employees")
    st.caption("Gross monthly salaries only. Taxes and deductions are not calculated.")
    st.metric("Total monthly gross (EUR)", f"{df.salary.sum():,.2f}")
    st.dataframe(df, hide_index=True)
    st.download_button("Download payroll CSV", df.to_csv(index=False), "payroll.csv")


load_secrets()
login()
init_db()
pages = {"Dashboard": dashboard, "Employees": employees, "Attendance": attendance,
         "Leave": leave, "Recruitment": recruitment, "Payroll": payroll,
         "Agent Team": ai_team}
choice = st.sidebar.radio("Menu", list(pages))
if st.sidebar.button("Log out"):
    st.session_state.ok = False
    st.rerun()
pages[choice]()
sync()
