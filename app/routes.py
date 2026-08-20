import json, os, secrets
from datetime import date
from functools import wraps
from flask import Blueprint, current_app, jsonify, request, session, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from .db import connect
from .intelligence import extract_text, sha256, classify_resume, parse_profile, match_resume, text_similarity

bp = Blueprint('api', __name__)

def db(): return connect(current_app.config['DATABASE'])
def require_auth(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not session.get('user_id'): return jsonify({'error':'Authentication required'}), 401
        return fn(*a, **kw)
    return wrapped

def user_company():
    if not session.get('user_id'): return None
    with db() as con:
        return con.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()

def rowdict(row): return dict(row) if row else None

@bp.get('/')
def index(): return send_from_directory(current_app.static_folder, 'index.html')
@bp.get('/apply/<token>')
def apply_page(token): return send_from_directory(current_app.static_folder, 'apply.html')

@bp.post('/api/login')
def login():
    data=request.get_json(force=True)
    with db() as con:
        u=con.execute('SELECT * FROM users WHERE email=?', (data.get('email','').lower().strip(),)).fetchone()
    if not u or not check_password_hash(u['password_hash'], data.get('password','')): return jsonify({'error':'Invalid credentials'}), 401
    session['user_id']=u['id']
    with db() as con:
        company=con.execute('SELECT * FROM companies WHERE id=?',(u['company_id'],)).fetchone()
    return jsonify({'user': {'id':u['id'],'name':u['name'],'email':u['email'],'role':u['role'],'company_id':u['company_id'],'company_name':company['name']}})

@bp.post('/api/signup')
def signup():
    data=request.get_json(force=True)
    name=data.get('name','').strip(); email=data.get('email','').lower().strip()
    password=data.get('password',''); company_name=data.get('company_name','').strip()
    role=data.get('role','recruiter').strip().lower()
    if not name or not email or not password or not company_name:
        return jsonify({'error':'Name, email, password and company name are required'}),400
    if len(password) < 8: return jsonify({'error':'Password must be at least 8 characters'}),400
    if role not in {'admin','recruiter','hr','hiring_manager'}: role='recruiter'
    with db() as con:
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():
            return jsonify({'error':'An account with that email already exists'}),409
        con.execute('INSERT INTO companies(name) VALUES (?)',(company_name,))
        company_id=con.execute('SELECT last_insert_rowid() id').fetchone()['id']
        con.execute('INSERT INTO users(company_id,name,email,password_hash,role) VALUES (?,?,?,?,?)',(company_id,name,email,generate_password_hash(password),'admin'))
        user_id=con.execute('SELECT last_insert_rowid() id').fetchone()['id']
    session['user_id']=user_id
    return jsonify({'user':{'id':user_id,'name':name,'email':email,'role':'admin','company_id':company_id,'company_name':company_name}}),201

@bp.post('/api/logout')
def logout(): session.clear(); return jsonify({'ok':True})

@bp.get('/api/me')
def me():
    u=user_company()
    if not u: return jsonify({'authenticated':False,'user':None})
    with db() as con: company=con.execute('SELECT * FROM companies WHERE id=?',(u['company_id'],)).fetchone()
    user=rowdict(u); user['company_name']=company['name'] if company else ''
    return jsonify({'authenticated':True,'user':user})

@bp.get('/api/team')
@require_auth
def team():
    u=user_company()
    with db() as con: members=con.execute('SELECT id,name,email,role FROM users WHERE company_id=? ORDER BY id',(u['company_id'],)).fetchall()
    return jsonify({'members':[rowdict(member) for member in members]})

@bp.post('/api/team/invite')
@require_auth
def invite_team_member():
    u=user_company()
    if u['role'] != 'admin': return jsonify({'error':'Only a company admin can invite teammates'}),403
    data=request.get_json(force=True); email=data.get('email','').lower().strip(); role=data.get('role','recruiter').strip().lower()
    if not email: return jsonify({'error':'Email is required'}),400
    if role not in {'recruiter','hr','hiring_manager'}: return jsonify({'error':'Invalid team role'}),400
    with db() as con:
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone(): return jsonify({'error':'That email already belongs to an account'}),409
        token=secrets.token_urlsafe(18)
        con.execute('INSERT INTO invitations(company_id,email,role,token) VALUES (?,?,?,?)',(u['company_id'],email,role,token))
    return jsonify({'email':email,'role':role,'invite_token':token}),201

@bp.get('/api/dashboard')
@require_auth
def dashboard():
    u=user_company(); cid=u['company_id']
    with db() as con:
        jobs=con.execute('SELECT * FROM jobs WHERE company_id=? ORDER BY id DESC',(cid,)).fetchall()
        stats={
            'jobs': con.execute('SELECT COUNT(*) n FROM jobs WHERE company_id=?',(cid,)).fetchone()['n'],
            'candidates': con.execute('SELECT COUNT(*) n FROM candidates WHERE company_id=?',(cid,)).fetchone()['n'],
            'applications': con.execute('SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.id=a.job_id WHERE j.company_id=?',(cid,)).fetchone()['n'],
            'shortlisted': con.execute("SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.id=a.job_id WHERE j.company_id=? AND a.status='shortlisted'",(cid,)).fetchone()['n'],
        }
        recent=con.execute('''SELECT a.*,c.name,c.email,j.title FROM applications a JOIN candidates c ON c.id=a.candidate_id JOIN jobs j ON j.id=a.job_id WHERE j.company_id=? ORDER BY a.id DESC LIMIT 8''',(cid,)).fetchall()
    return jsonify({'stats':stats,'jobs':[rowdict(x) for x in jobs],'recent':[rowdict(x) for x in recent]})

@bp.post('/api/jobs')
@require_auth
def create_job():
    u=user_company(); d=request.get_json(force=True)
    required=d.get('required_skills','').strip()
    if not d.get('title') or not required: return jsonify({'error':'Title and required skills are required'}),400
    token=secrets.token_urlsafe(9)
    with db() as con:
        con.execute('INSERT INTO jobs(company_id,title,department,description,required_skills,preferred_skills,deadline,public_token) VALUES (?,?,?,?,?,?,?,?)',(u['company_id'],d['title'],d.get('department','Engineering'),d.get('description',''),required,d.get('preferred_skills',''),d.get('deadline',''),token))
        jid=con.execute('SELECT last_insert_rowid() id').fetchone()['id']
    return jsonify({'id':jid,'token':token,'apply_url':request.host_url.rstrip('/')+'/apply/'+token}),201

@bp.get('/api/jobs/<int:job_id>')
@require_auth
def get_job(job_id):
    u=user_company()
    with db() as con:
        job=con.execute('SELECT * FROM jobs WHERE id=? AND company_id=?',(job_id,u['company_id'])).fetchone()
        if not job:return jsonify({'error':'Job not found'}),404
        apps=con.execute('''SELECT a.*,c.name,c.email,c.phone,c.location,c.resume_filename,c.resume_text FROM applications a JOIN candidates c ON c.id=a.candidate_id WHERE a.job_id=? ORDER BY a.score DESC,a.id DESC''',(job_id,)).fetchall()
    return jsonify({'job':rowdict(job),'applications':[rowdict(a) for a in apps]})

@bp.get('/api/candidates/<int:candidate_id>')
@require_auth
def candidate_detail(candidate_id):
    u=user_company()
    with db() as con:
        c=con.execute('SELECT * FROM candidates WHERE id=? AND company_id=?',(candidate_id,u['company_id'])).fetchone()
        if not c:return jsonify({'error':'Candidate not found'}),404
        apps=con.execute('SELECT a.*,j.title FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.candidate_id=? ORDER BY a.id DESC',(candidate_id,)).fetchall()
        versions=con.execute('SELECT * FROM candidate_versions WHERE candidate_id=? ORDER BY id DESC',(candidate_id,)).fetchall()
    return jsonify({'candidate':rowdict(c),'applications':[rowdict(a) for a in apps],'versions':[rowdict(v) for v in versions]})

def process_application(job, file, source='manual', form=None):
    data=file.read(); filename=file.filename or 'resume.txt'
    digest=sha256(data); text=extract_text(filename,data); classification=classify_resume(text)
    profile=parse_profile(text)
    if form:
        profile['name']=form.get('name') or profile['name']; profile['email']=form.get('email') or profile['email']; profile['phone']=form.get('phone') or profile['phone']
    with db() as con:
        existing=con.execute('SELECT * FROM candidates WHERE company_id=? AND email=? AND email<>""',(job['company_id'],profile['email'])).fetchone() if profile['email'] else None
        if existing:
            candidate_id=existing['id']; sim=text_similarity(existing['resume_text'],text)
        else:
            same_hash=con.execute('SELECT * FROM candidates WHERE company_id=? AND file_sha256=?',(job['company_id'],digest)).fetchone()
            candidate_id=same_hash['id'] if same_hash else None; sim=1.0 if same_hash else 0
        if not candidate_id:
            con.execute('INSERT INTO candidates(company_id,name,email,phone,location,resume_text,resume_filename,file_sha256,source) VALUES (?,?,?,?,?,?,?,?,?)',(job['company_id'],profile['name'],profile['email'],profile['phone'],profile['location'],text,filename,digest,source))
            candidate_id=con.execute('SELECT last_insert_rowid() id').fetchone()['id']
        else:
            con.execute('UPDATE candidates SET name=COALESCE(NULLIF(?,""),name),phone=COALESCE(NULLIF(?,""),phone),resume_text=?,resume_filename=?,file_sha256=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(profile['name'],profile['phone'],text,filename,digest,candidate_id))
        con.execute('INSERT INTO candidate_versions(candidate_id,file_sha256,similarity,filename) VALUES (?,?,?,?)',(candidate_id,digest,sim,filename))
        score,matched,missing,evidence=match_resume(text,job['required_skills'],job['preferred_skills'])
        duplicate_of=None
        dup=con.execute('SELECT id FROM applications WHERE job_id=? AND candidate_id<>? AND score>=0',(job['id'],candidate_id)).fetchall()
        for d in dup:
            other=con.execute('SELECT resume_text FROM candidates WHERE id=(SELECT candidate_id FROM applications WHERE id=?)',(d['id'],)).fetchone()
            if other and text_similarity(other['resume_text'],text)>=0.92: duplicate_of=d['id']; break
        con.execute('''INSERT INTO applications(job_id,candidate_id,status,score,matched_skills,missing_skills,evidence,duplicate_of,classification) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(job_id,candidate_id) DO UPDATE SET score=excluded.score,matched_skills=excluded.matched_skills,missing_skills=excluded.missing_skills,evidence=excluded.evidence,duplicate_of=excluded.duplicate_of,classification=excluded.classification''',(job['id'],candidate_id,'new',score,json.dumps(matched),json.dumps(missing),json.dumps(evidence),duplicate_of,classification))
        app_id=con.execute('SELECT id FROM applications WHERE job_id=? AND candidate_id=?',(job['id'],candidate_id)).fetchone()['id']
    return {'application_id':app_id,'candidate_id':candidate_id,'classification':classification,'score':score,'matched_skills':matched,'missing_skills':missing,'evidence':evidence,'duplicate_of':duplicate_of,'profile':profile}

@bp.post('/api/jobs/<int:job_id>/upload')
@require_auth
def recruiter_upload(job_id):
    u=user_company()
    with db() as con: job=con.execute('SELECT * FROM jobs WHERE id=? AND company_id=?',(job_id,u['company_id'])).fetchone()
    if not job:return jsonify({'error':'Job not found'}),404
    files=request.files.getlist('files')
    if not files:return jsonify({'error':'Attach at least one file'}),400
    results=[]
    for f in files:
        try: results.append(process_application(job,f,'manual'))
        except Exception as e: results.append({'filename':f.filename,'error':str(e)})
    return jsonify({'results':results})

@bp.get('/api/public/jobs/<token>')
def public_job(token):
    with db() as con:
        job=con.execute('SELECT id,title,department,description,required_skills,preferred_skills,deadline,public_token,status FROM jobs WHERE public_token=?',(token,)).fetchone()
    if not job:return jsonify({'error':'Application link not found'}),404
    if job['deadline'] and job['deadline'] < date.today().isoformat(): return jsonify({'error':'Applications are closed for this role'}),410
    return jsonify({'job':rowdict(job)})

@bp.post('/api/public/jobs/<token>/apply')
def public_apply(token):
    with db() as con: job=con.execute('SELECT * FROM jobs WHERE public_token=?',(token,)).fetchone()
    if not job:return jsonify({'error':'Application link not found'}),404
    if job['deadline'] and job['deadline'] < date.today().isoformat(): return jsonify({'error':'Applications are closed'}),410
    f=request.files.get('resume')
    if not f:return jsonify({'error':'Resume file is required'}),400
    try: result=process_application(job,f,'public',request.form)
    except Exception as e:return jsonify({'error':str(e)}),400
    return jsonify({'message':'Application submitted','result':result}),201

@bp.patch('/api/applications/<int:app_id>')
@require_auth
def update_application(app_id):
    u=user_company(); d=request.get_json(force=True); status=d.get('status')
    if status not in {'new','review','shortlisted','rejected','hired'}: return jsonify({'error':'Invalid status'}),400
    with db() as con:
        con.execute('''UPDATE applications SET status=? WHERE id=? AND job_id IN (SELECT id FROM jobs WHERE company_id=?)''',(status,app_id,u['company_id']))
        app=con.execute('SELECT a.*,c.name,c.email,j.title FROM applications a JOIN candidates c ON c.id=a.candidate_id JOIN jobs j ON j.id=a.job_id WHERE a.id=?',(app_id,)).fetchone()
        if not app:return jsonify({'error':'Application not found'}),404
        if status in {'shortlisted','rejected','hired'}:
            subject=f'Application update — {app["title"]}'
            body=f'Dear {app["name"]}, your application status has been updated to {status.upper()}. This is a demo notification queued by ULTRONREQ.'
            con.execute('INSERT INTO notifications(company_id,candidate_id,type,subject,body) VALUES (?,?,?,?,?)',(u['company_id'],app['candidate_id'],'application_update',subject,body))
    return jsonify({'application':rowdict(app)})

@bp.get('/api/notifications')
@require_auth
def notifications():
    u=user_company()
    with db() as con: rows=con.execute('SELECT * FROM notifications WHERE company_id=? ORDER BY id DESC LIMIT 20',(u['company_id'],)).fetchall()
    return jsonify({'notifications':[rowdict(x) for x in rows]})

@bp.post('/api/integrations/email/intake')
def email_intake():
    """Demo mailbox adapter: accepts multipart attachments and job token. Real Gmail OAuth can be plugged into this endpoint later."""
    token=request.form.get('job_token','')
    with db() as con: job=con.execute('SELECT * FROM jobs WHERE public_token=?',(token,)).fetchone()
    if not job:return jsonify({'error':'Valid job_token required'}),400
    files=request.files.getlist('attachments')
    if not files:return jsonify({'error':'No attachments'}),400
    out=[]
    for f in files:
        try: out.append(process_application(job,f,'email'))
        except Exception as e: out.append({'filename':f.filename,'error':str(e)})
    return jsonify({'source':'email','results':out})
