import hashlib, io, re
from difflib import SequenceMatcher
from pypdf import PdfReader
from docx import Document

SKILL_ALIASES = {
    "python": ["python"], "fastapi": ["fastapi"], "django": ["django"], "flask": ["flask"],
    "sql": ["sql", "postgresql", "mysql", "sqlite"], "aws": ["aws", "amazon web services"],
    "docker": ["docker"], "kubernetes": ["kubernetes", "k8s"], "redis": ["redis"],
    "javascript": ["javascript", "js"], "typescript": ["typescript", "ts"], "react": ["react", "reactjs"],
    "next.js": ["next.js", "nextjs"], "css": ["css"], "html": ["html"], "tableau": ["tableau"],
    "excel": ["excel", "microsoft excel"], "power bi": ["power bi", "powerbi"], "statistics": ["statistics"],
    "pandas": ["pandas"], "numpy": ["numpy"], "java": ["java"], "c++": ["c++"], "git": ["git", "github"],
}

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def extract_text(filename, data):
    ext = filename.lower().rsplit('.', 1)[-1] if '.' in filename else ''
    if ext == 'pdf':
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if ext == 'docx':
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs).strip()
    if ext in {'txt','md'}:
        return data.decode('utf-8', errors='ignore').strip()
    raise ValueError('Supported formats: PDF, DOCX, TXT, MD')

def classify_resume(text):
    t = text.lower()
    signals = ['experience', 'education', 'skills', 'projects', 'work experience', 'resume', 'curriculum vitae']
    hits = sum(1 for s in signals if s in t)
    if len(text.strip()) < 120 or hits < 2:
        return 'REVIEW'
    return 'RESUME'

def parse_profile(text):
    lines = [re.sub(r'\s+', ' ', x).strip() for x in text.splitlines() if x.strip()]
    email = (re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', text) or [None])[0]
    phone_m = re.search(r'(?:\+?\d[\d\s().-]{8,}\d)', text)
    phone = phone_m.group(0).strip() if phone_m else ''
    name = ''
    for line in lines[:10]:
        if '@' not in line and not re.search(r'\d', line) and 2 <= len(line.split()) <= 5:
            if not any(k in line.lower() for k in ['resume','curriculum','engineer','developer','student','profile']):
                name = line
                break
    return {'name': name or 'Unknown Candidate', 'email': email or '', 'phone': phone, 'location': ''}

def normalize_skills(csv):
    return [x.strip().lower() for x in re.split(r'[,;\n]+', csv or '') if x.strip()]

def skill_present(text, skill):
    t = text.lower()
    aliases = SKILL_ALIASES.get(skill.lower(), [skill.lower()])
    return any(re.search(r'(?<![a-z0-9])' + re.escape(a) + r'(?![a-z0-9])', t) for a in aliases)

def match_resume(text, required, preferred):
    req = normalize_skills(required)
    pref = normalize_skills(preferred)
    matched_req = [s for s in req if skill_present(text, s)]
    matched_pref = [s for s in pref if skill_present(text, s)]
    missing = [s for s in req if s not in matched_req]
    req_score = (len(matched_req) / len(req) * 75) if req else 75
    pref_score = (len(matched_pref) / len(pref) * 15) if pref else 15
    evidence_score = 10 if len(text) >= 500 else 5
    score = round(min(100, req_score + pref_score + evidence_score), 1)
    evidence = []
    for s in matched_req + matched_pref:
        idx = text.lower().find(s.lower())
        if idx >= 0:
            start, end = max(0, idx-55), min(len(text), idx+100)
            evidence.append({'skill': s, 'snippet': re.sub(r'\s+', ' ', text[start:end]).strip()})
    return score, matched_req + matched_pref, missing, evidence

def text_similarity(a,b):
    a = re.sub(r'\W+', ' ', (a or '').lower())[:12000]
    b = re.sub(r'\W+', ' ', (b or '').lower())[:12000]
    return round(SequenceMatcher(None, a, b).ratio(), 4)
