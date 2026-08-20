# ULTRONREQ

Multi-company recruitment intelligence SaaS for creating hiring campaigns, collecting applications, and making evidence-backed decisions.

## Included
- Recruiter authentication and company workspace
- Company signup with admin, recruiter, HR, and hiring manager roles
- Team invitations within an organization workspace
- Job creation with required/preferred skills and deadline
- Unique public application link
- Candidate self-application
- Recruiter multi-resume upload
- PDF, DOCX, TXT, MD extraction
- Resume classification (`RESUME` / `REVIEW`)
- Candidate profile extraction
- SHA-256 exact duplicate detection
- Email-based identity matching
- Resume version similarity tracking
- Evidence-backed deterministic skill matching
- Global ranking per job
- Candidate detail + evidence view
- Shortlist/reject/hire workflow
- Notification queue
- Demo email intake API for future Gmail/Outlook connector
- Responsive dark neon UI matching the supplied design direction
- SQLite for zero-config local running
- Docker support

## Run locally
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```
Open http://127.0.0.1:5000

Demo login:
- Email: `demo@ultronreq.ai`
- Password: `demo123`

New teams can select **Create account** on the sign-in screen to create a company workspace. Candidate application links are public and do not require a candidate account.

## Upload to GitHub
Create an empty GitHub repository, then run these commands from this folder:
```bash
git remote add origin https://github.com/<your-username>/<repository-name>.git
git push -u origin main
```

The repository excludes the local SQLite database, uploaded resumes, virtual environment, and environment files through `.gitignore`.

## Test the public application flow
1. Sign in.
2. Open Jobs → Create New Job.
3. Copy the application link.
4. Open it in another browser/incognito window.
5. Submit a PDF/DOCX/TXT resume.
6. Return to the recruiter dashboard and open the job.
7. Review the ranked candidate and evidence.
8. Change the status to Shortlisted or Rejected; a notification is queued.

## Email intake demo
POST multipart form data to:
`POST /api/integrations/email/intake`

Fields:
- `job_token`: public token for a job
- `attachments`: one or more PDF/DOCX/TXT files

This endpoint is deliberately connector-ready rather than pretending Gmail OAuth is implemented. A real Gmail connector can map new-message attachments into this endpoint.

## Architecture
The MVP intentionally avoids requiring paid AI APIs. Matching is deterministic and reproducible, making it easy to demo offline. An LLM provider can be added behind `app/intelligence.py` for richer extraction/classification while keeping the current fallback.

## Production upgrades
- PostgreSQL + Redis/Celery
- Object storage (S3-compatible)
- Gmail/Outlook OAuth workers
- OCR for scanned PDFs
- CSRF protection and rate limiting
- Stronger tenant isolation and RBAC
- Audit log and immutable decision trail
- Automated email delivery provider
- Background processing and job scheduler
- LLM extraction with structured JSON schema + deterministic validation
