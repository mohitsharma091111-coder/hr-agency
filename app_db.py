import sqlite3
from contextlib import closing

from agents import DB

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, name TEXT, role TEXT,
  email TEXT, joined TEXT, salary REAL);
CREATE TABLE IF NOT EXISTS attendance(day TEXT, emp_id INTEGER, status TEXT,
  PRIMARY KEY(day, emp_id));
CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY, emp_id INTEGER, start TEXT,
  finish TEXT, reason TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS candidates(id INTEGER PRIMARY KEY, name TEXT, position TEXT,
  client TEXT, stage TEXT, recruiter TEXT);
"""


def create():
    with closing(sqlite3.connect(DB)) as con, con:
        con.executescript(SCHEMA)
