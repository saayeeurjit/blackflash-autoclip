import os, re, uuid, json, tempfile, subprocess
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, render_template, request, jsonify, abort, redirect
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import boto3
from botocore.config import Config

load_dotenv()
BASE=Path(__file__).resolve().parent
app=Flask(__name__)
app.config['SECRET_KEY']=os.getenv('APP_SECRET','dev-only-change-me')
app.config['MAX_CONTENT_LENGTH']=int(os.getenv('MAX_UPLOAD_GB','4'))*1024**3
uri=os.getenv('DATABASE_URL','sqlite:///'+str(BASE/'local.db'))
if uri.startswith('postgres://'): uri=uri.replace('postgres://','postgresql://',1)
app.config['SQLALCHEMY_DATABASE_URI']=uri
app.config['SQLALCHEMY_TRACK_MODIFICATIONS']=False
db=SQLAlchemy(app)
ALLOWED={'.mp4','.mov','.mkv','.webm','.m4v'}

class Source(db.Model):
    id=db.Column(db.String(36),primary_key=True); platform=db.Column(db.String(24)); title=db.Column(db.Text); creator=db.Column(db.String(255)); url=db.Column(db.Text,unique=True); live=db.Column(db.Boolean,default=True); discovered_at=db.Column(db.DateTime,default=lambda:datetime.now(timezone.utc)); status=db.Column(db.String(32),default='discovered'); authorised=db.Column(db.Boolean,default=False)
class Job(db.Model):
    id=db.Column(db.String(36),primary_key=True); source_id=db.Column(db.String(36),db.ForeignKey('source.id')); source_name=db.Column(db.String(255)); object_key=db.Column(db.Text); status=db.Column(db.String(24),default='queued'); created_at=db.Column(db.DateTime,default=lambda:datetime.now(timezone.utc)); error=db.Column(db.Text)
class Clip(db.Model):
    id=db.Column(db.String(36),primary_key=True); job_id=db.Column(db.String(36),db.ForeignKey('job.id')); filename=db.Column(db.String(255)); object_key=db.Column(db.Text); start=db.Column(db.Float); end=db.Column(db.Float); score=db.Column(db.Float); signals=db.Column(db.Text); hook=db.Column(db.String(180)); transcript=db.Column(db.Text); created_at=db.Column(db.DateTime,default=lambda:datetime.now(timezone.utc)); approved=db.Column(db.Boolean,default=False)
class ChatSignal(db.Model):
    id=db.Column(db.Integer,primary_key=True); source_id=db.Column(db.String(36),db.ForeignKey('source.id')); occurred_at=db.Column(db.DateTime,default=lambda:datetime.now(timezone.utc)); message_count=db.Column(db.Integer,default=1); text=db.Column(db.Text)

with app.app_context(): db.create_all()

@app.before_request
def dashboard_auth():
    if request.path in {'/api/health','/api/ingest','/api/chat-events'}: return None
    user=os.getenv('DASHBOARD_USER','admin'); password=os.getenv('DASHBOARD_PASSWORD','')
    auth=request.authorization
    if not password or not auth or auth.username != user or auth.password != password:
        return ('Authentication required',401,{'WWW-Authenticate':'Basic realm=\"Black Flash AutoClip\"'})

def s3():
    required=['S3_ENDPOINT_URL','S3_BUCKET','S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY']
    if not all(os.getenv(x) for x in required): raise RuntimeError('Object storage is not configured. Add the S3-compatible storage settings in Render.')
    return boto3.client('s3',endpoint_url=os.getenv('S3_ENDPOINT_URL'),aws_access_key_id=os.getenv('S3_ACCESS_KEY_ID'),aws_secret_access_key=os.getenv('S3_SECRET_ACCESS_KEY'),region_name=os.getenv('S3_REGION','auto'),config=Config(signature_version='s3v4'))
def put_file(path,key,content_type='application/octet-stream'):
    s3().upload_file(str(path),os.environ['S3_BUCKET'],key,ExtraArgs={'ContentType':content_type})
def signed(key): return s3().generate_presigned_url('get_object',Params={'Bucket':os.environ['S3_BUCKET'],'Key':key},ExpiresIn=3600)
def authorised_request():
    token=os.getenv('INGEST_TOKEN','')
    return bool(token) and request.headers.get('Authorization','')==f'Bearer {token}'
def safe_gta6(title):
    bad=re.compile(r'\b(GTA\s*V|GTA\s*5|countdown|leak|rumou?r|speculation|fake|fan[- ]?made|trailer reaction)\b',re.I)
    good=re.compile(r'\b(GTA\s*VI|GTA\s*6|Grand Theft Auto VI)\b',re.I)
    return bool(good.search(title or '') and not bad.search(title or ''))
@app.get('/')
def home(): return render_template('index.html')
@app.get('/api/health')
def health(): return jsonify(ok=True,db='connected',storage_configured=all(os.getenv(k) for k in ['S3_ENDPOINT_URL','S3_BUCKET','S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY']))
@app.get('/api/status')
def status():
    return jsonify(youtube_configured=bool(os.getenv('YOUTUBE_API_KEY')),twitch_configured=bool(os.getenv('TWITCH_CLIENT_ID') and os.getenv('TWITCH_CLIENT_SECRET')),storage_configured=all(os.getenv(k) for k in ['S3_ENDPOINT_URL','S3_BUCKET','S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY']),ingest_ready=bool(os.getenv('INGEST_TOKEN')),mode='GTA VI only; human review required; never auto-publish')
@app.get('/api/sources')
def sources():
    rows=Source.query.order_by(Source.discovered_at.desc()).limit(100).all()
    return jsonify([dict(id=x.id,platform=x.platform,title=x.title,creator=x.creator,url=x.url,live=x.live,status=x.status,authorised=x.authorised,discovered_at=x.discovered_at.isoformat()) for x in rows])
@app.get('/api/clips')
def clips():
    rows=Clip.query.order_by(Clip.created_at.desc()).limit(200).all()
    out=[]
    for x in rows:
        try: media=signed(x.object_key) if x.object_key else None
        except Exception: media=None
        out.append(dict(id=x.id,filename=x.filename,start=round(x.start,1),end=round(x.end,1),score=round(x.score,1),signals=json.loads(x.signals or '{}'),hook=x.hook,transcript=x.transcript,approved=x.approved,media_url=media,created_at=x.created_at.isoformat()))
    return jsonify(out)
@app.post('/api/ingest')
def ingest():
    # Only creator-owned or creator-authorised footage may enter this endpoint.
    if not authorised_request(): return jsonify(error='Invalid ingest token'),401
    f=request.files.get('video'); creator=(request.form.get('creator') or 'Authorised creator').strip(); platform=(request.form.get('platform') or 'Creator upload').strip()
    if request.form.get('permission_confirmed')!='yes': return jsonify(error='Creator permission confirmation is required.'),400
    if not f or not f.filename: return jsonify(error='Video file missing'),400
    ext=Path(secure_filename(f.filename)).suffix.lower()
    if ext not in ALLOWED: return jsonify(error='Use MP4, MOV, MKV, WEBM or M4V'),400
    sid=str(uuid.uuid4()); jid=str(uuid.uuid4()); key=f'sources/{sid}/{secure_filename(f.filename)}'
    with tempfile.NamedTemporaryFile(suffix=ext) as tmp:
        f.save(tmp.name); put_file(tmp.name,key,'video/mp4' if ext=='.mp4' else 'application/octet-stream')
    src=Source(id=sid,platform=platform,title=(request.form.get('title') or f.filename)[:500],creator=creator,url=f'creator-upload://{sid}',live=False,status='authorised_upload',authorised=True)
    db.session.add(src); db.session.add(Job(id=jid,source_id=sid,source_name=f.filename,object_key=key)); db.session.commit()
    return jsonify(ok=True,source_id=sid,job_id=jid,message='Authorised footage received and queued for analysis.'),202
@app.post('/api/chat-events')
def chat_events():
    if not authorised_request(): return jsonify(error='Invalid ingest token'),401
    d=request.get_json(force=True); sid=d.get('source_id'); count=max(1,min(10000,int(d.get('message_count',1))))
    if not Source.query.get(sid): return jsonify(error='Unknown source_id'),404
    db.session.add(ChatSignal(source_id=sid,message_count=count,text=(d.get('sample_text') or '')[:1000])); db.session.commit()
    return jsonify(ok=True)
@app.post('/api/clips/<cid>/approve')
def approve(cid):
    x=Clip.query.get_or_404(cid); x.approved=True; db.session.commit(); return jsonify(ok=True,approved=True)
@app.post('/api/clips/<cid>/reject')
def reject(cid):
    x=Clip.query.get_or_404(cid); x.approved=False; db.session.commit(); return jsonify(ok=True,rejected=True)
@app.get('/api/sources/<sid>/upload-url')
def upload_url(sid): abort(404) # Uploads must use authenticated creator ingest; no public unsigned URL.
@app.get('/api/discover')
def discover_manual(): return jsonify(error='Discovery runs continuously in the worker. Refresh this dashboard for the latest scan.'),405
@app.get('/api/clips/<cid>/download')
def download(cid):
    x=Clip.query.get_or_404(cid)
    if not x.approved: return jsonify(error='Approve this draft before downloading.'),403
    return redirect(signed(x.object_key))
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT','5000')))
