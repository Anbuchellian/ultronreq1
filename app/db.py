import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'recruiter',
  FOREIGN KEY(company_id) REFERENCES companies(id)
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL,
  title TEXT NOT NULL,
  department TEXT,
  description TEXT,
  required_skills TEXT,
  preferred_skills TEXT,
  deadline TEXT,
  public_token TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(company_id) REFERENCES companies(id)
);
CREATE TABLE IF NOT EXISTS candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL,
  name TEXT,
  email TEXT,
  phone TEXT,
  location TEXT,
  resume_text TEXT,
  resume_filename TEXT,
  file_sha256 TEXT,
  source TEXT DEFAULT 'manual',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(company_id) REFERENCES companies(id)
);
CREATE TABLE IF NOT EXISTS applications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  candidate_id INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'new',
  score REAL DEFAULT 0,
  matched_skills TEXT,
  missing_skills TEXT,
  evidence TEXT,
  duplicate_of INTEGER,
  classification TEXT DEFAULT 'RESUME',
  applied_at TEXT DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(job_id, candidate_id),
  FOREIGN KEY(job_id) REFERENCES jobs(id),
  FOREIGN KEY(candidate_id) REFERENCES candidates(id)
);
CREATE TABLE IF NOT EXISTS candidate_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  candidate_id INTEGER NOT NULL,
  file_sha256 TEXT NOT NULL,
  similarity REAL DEFAULT 0,
  filename TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(candidate_id) REFERENCES candidates(id)
);
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL,
  candidate_id INTEGER,
  type TEXT NOT NULL,
  subject TEXT,
  body TEXT,
  status TEXT DEFAULT 'queued',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(company_id) REFERENCES companies(id)
);
CREATE TABLE IF NOT EXISTS invitations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL,
  email TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'recruiter',
  token TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(company_id) REFERENCES companies(id)
);
"""

@contextmanager
def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()

def init_db(path):
    with connect(path) as con:
        con.executescript(SCHEMA)

def seed_demo(path):
    from werkzeug.security import generate_password_hash
    import secrets
    with connect(path) as con:
        if con.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return
        con.execute("INSERT INTO companies(name) VALUES (?)", ("ACME Technologies",))
        cid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("INSERT INTO users(company_id,name,email,password_hash) VALUES (?,?,?,?)", (cid,"Sarah Recruiter","demo@ultronreq.ai",generate_password_hash("demo123")))
        jobs = [
            ("Senior Python Developer","Engineering","Build scalable backend services and APIs with Python, FastAPI and PostgreSQL.","Python,FastAPI,SQL,AWS,Docker","Kubernetes,Redis","2026-08-30"),
            ("Data Analyst","Analytics","Analyze product data, create dashboards and communicate insights.","Python,SQL,Tableau,Excel","Power BI,Statistics","2026-09-05"),
            ("Frontend Engineer","Engineering","Build responsive interfaces using modern JavaScript frameworks.","JavaScript,React,CSS,HTML","TypeScript,Next.js","2026-09-12")
        ]
        for j in jobs:
            con.execute("INSERT INTO jobs(company_id,title,department,description,required_skills,preferred_skills,deadline,public_token) VALUES (?,?,?,?,?,?,?,?)", (cid,*j,secrets.token_urlsafe(10)))
