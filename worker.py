import os, re, time, uuid, json, tempfile, subprocess, logging
from datetime import datetime, timezone
from pathlib import Path
import requests, numpy as np, cv2
from dotenv import load_dotenv
from pydub import AudioSegment
from sqlalchemy import create_engine, text
from app import app, db
with app.app_context(): db.create_all()
import boto3
from botocore.config import Config

load_dotenv(); logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s'); log=logging.getLogger('autoclip-worker')
uri=os.getenv('DATABASE_URL','sqlite:///local.db'); uri=uri.replace('postgres://','postgresql://',1) if uri.startswith('postgres://') else uri
engine=create_engine(uri,pool_pre_ping=True)
def store(): return boto3.client('s3',endpoint_url=os.getenv('S3_ENDPOINT_URL'),aws_access_key_id=os.getenv('S3_ACCESS_KEY_ID'),aws_secret_access_key=os.getenv('S3_SECRET_ACCESS_KEY'),region_name=os.getenv('S3_REGION','auto'),config=Config(signature_version='s3v4'))
def s3ready(): return all(os.getenv(k) for k in ['S3_ENDPOINT_URL','S3_BUCKET','S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY'])
def good_title(t):
    return bool(re.search(r'\b(GTA\s*VI|GTA\s*6|Grand Theft Auto VI)\b',t or '',re.I) and not re.search(r'\b(GTA\s*V|GTA\s*5|countdown|leak|rumou?r|speculation|fake|fan[- ]?made|trailer reaction)\b',t or '',re.I))
def youtube():
    key=os.getenv('YOUTUBE_API_KEY'); out=[]
    if not key: return out
    for q in ['GTA VI gameplay','GTA 6 live gameplay']:
        r=requests.get('https://www.googleapis.com/youtube/v3/search',params={'part':'snippet','q':q,'type':'video','eventType':'live','maxResults':25,'key':key},timeout=25); r.raise_for_status()
        for it in r.json().get('items',[]):
            sn=it.get('snippet',{}); vid=it.get('id',{}).get('videoId'); title=sn.get('title','')
            if vid and good_title(title): out.append(('YouTube',title,sn.get('channelTitle',''),f'https://www.youtube.com/watch?v={vid}'))
    return out
def twitch():
    cid=os.getenv('TWITCH_CLIENT_ID'); sec=os.getenv('TWITCH_CLIENT_SECRET'); gid=os.getenv('TWITCH_GTA6_GAME_ID'); out=[]
    if not cid or not sec or not gid: return out
    r=requests.post('https://id.twitch.tv/oauth2/token',params={'client_id':cid,'client_secret':sec,'grant_type':'client_credentials'},timeout=20); r.raise_for_status(); tok=r.json()['access_token']
    r=requests.get('https://api.twitch.tv/helix/streams',headers={'Client-ID':cid,'Authorization':f'Bearer {tok}'},params={'game_id':gid,'first':100},timeout=20); r.raise_for_status()
    for x in r.json().get('data',[]):
        title=x.get('title','')
        if good_title(title): out.append(('Twitch',title,x.get('user_name',''),f"https://twitch.tv/{x.get('user_login','')}"))
    return out
def scan():
    found=[]
    for fn in (youtube,twitch):
        try: found+=fn()
        except Exception as e: log.warning('Discovery %s failed: %s',fn.__name__,e)
    with engine.begin() as c:
        for platform,title,creator,url in found:
            c.execute(text("""INSERT INTO source(id,platform,title,creator,url,live,discovered_at,status,authorised) VALUES(:id,:p,:t,:c,:u,true,:now,'discovered',false) ON CONFLICT(url) DO UPDATE SET title=EXCLUDED.title,live=true,discovered_at=EXCLUDED.discovered_at"""),{'id':str(uuid.uuid4()),'p':platform,'t':title,'c':creator,'u':url,'now':datetime.now(timezone.utc)})
    log.info('Discovery complete: %s eligible live listings',len(found))
def scene_changes(path,duration):
    cap=cv2.VideoCapture(str(path)); fps=cap.get(cv2.CAP_PROP_FPS) or 30; total=cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0; step=max(1,int(fps*2)); prev=None; hits=[]; i=0
    while cap.isOpened():
        ok,frame=cap.read()
        if not ok: break
        if i%step==0:
            small=cv2.resize(frame,(160,90)); gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
            if prev is not None:
                diff=float(cv2.absdiff(gray,prev).mean())
                if diff>24: hits.append(i/fps)
            prev=gray
        i+=1
    cap.release(); return hits

def transcribe(path):
    try:
        from faster_whisper import WhisperModel
        model=WhisperModel(os.getenv('WHISPER_MODEL','tiny'),device='cpu',compute_type='int8')
        segments,_=model.transcribe(str(path),vad_filter=True,word_timestamps=False)
        return [{'start':float(s.start),'end':float(s.end),'text':s.text.strip()} for s in segments]
    except Exception as e: log.warning('Speech-to-text unavailable: %s',e); return []
def analyze(path,source_id):
    audio=AudioSegment.from_file(path).set_channels(1).set_frame_rate(11025); dur=len(audio)/1000; rms=[]
    for t in range(0,len(audio),1000): rms.append((t/1000,float(audio[t:t+1000].rms)))
    vals=np.array([v for _,v in rms],dtype=float); mean=float(vals.mean()) if len(vals) else 0; std=float(vals.std()) if len(vals) else 0
    peaks=[t for t,v in rms if v>max(mean+0.9*std,np.percentile(vals,78)*1.15 if len(vals) else 0)]
    scenes=scene_changes(path,dur); transcript=transcribe(path)
    with engine.connect() as c:
        chat=c.execute(text('SELECT COALESCE(SUM(message_count),0) FROM chat_signal WHERE source_id=:sid'),{'sid':source_id}).scalar() or 0
    moments=[]
    for t in peaks:
        start=max(0,t-9); end=min(dur,start+38)
        if end-start>=12 and (not moments or start-moments[-1][1]>8): moments.append([start,end])
        elif moments: moments[-1][1]=min(dur,max(moments[-1][1],end))
    if not moments and dur>0: moments=[[0,min(dur,35)]]
    candidates=[]
    for a,b in moments[:12]:
        energy=sum(1 for p in peaks if a<=p<=b); cuts=sum(1 for p in scenes if a<=p<=b)
        words=[x['text'] for x in transcript if x['end']>=a and x['start']<=b]; tx=' '.join(words)
        reaction=sum(bool(re.search(r'\b(WHAT|NO WAY|OH MY|INSANE|BRO|WOW|LET.S GO|UNBELIEVABLE|CRAZY|HOLY)\b',tx,re.I)) for _ in [0])
        chat_score=min(1,chat/100); raw=energy*3+cuts*2+reaction*8+chat_score*10
        score=min(99,round(35+raw,1)); hook=make_hook(tx)
        candidates.append((a,b,score,{'audio_peaks':energy,'scene_changes':cuts,'reaction_language':bool(reaction),'chat_messages_total':int(chat)},hook,tx))
    return candidates,transcript

def make_hook(tx):
    words=re.findall(r"[A-Za-z0-9']+",tx or '')
    if any(w.lower() in {'what','no','bro','insane','crazy','wow'} for w in words): return 'WAIT… DID THAT JUST HAPPEN?'
    return 'THIS GTA VI MOMENT IS WILD'
def srt_text(segments,a,b):
    def stamp(t):
        ms=int(max(0,t)*1000); h=ms//3600000; m=(ms%3600000)//60000; s=(ms%60000)//1000; z=ms%1000; return f'{h:02}:{m:02}:{s:02},{z:03}'
    out=[]; n=1
    for seg in segments:
        st=max(a,seg['start']); en=min(b,seg['end'])
        if en<=st: continue
        out += [str(n),f'{stamp(st-a)} --> {stamp(en-a)}',seg['text'],'']; n+=1
    return '\n'.join(out)
def render_clip(src,dst,a,b,hook,segments):
    sub=dst.with_suffix('.srt'); sub.write_text(srt_text(segments,a,b),encoding='utf-8')
    # Blurred full-frame background keeps the complete landscape action visible; foreground is fitted, not destructively center-cropped.
    hook_esc=hook.replace(':','\\:').replace("'","\\'")
    vf=("split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:8,eq=brightness=-0.18[blur];"
        "[fg]scale=1040:1460:force_original_aspect_ratio=decrease,pad=1040:1460:(ow-iw)/2:(oh-ih)/2,zoompan=z='if(lte(mod(on,180),24),1.06,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1040x1460:fps=30[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2-80,"
        f"drawtext=text='{hook_esc}':font='DejaVu Sans':fontsize=64:fontcolor=white:borderw=5:bordercolor=black:x=(w-text_w)/2:y=120:box=1:boxcolor=black@0.45:boxborderw=18,"
        "subtitles='"+str(sub).replace("'","\\'")+"':force_style='FontName=DejaVu Sans,FontSize=17,Bold=1,Outline=2,Shadow=1,Alignment=2,MarginV=250',format=yuv420p")
    cmd=['ffmpeg','-y','-ss',str(a),'-i',str(src),'-t',str(max(1,b-a)),'-vf',vf,'-r','30','-c:v','libx264','-preset','veryfast','-crf','20','-af','acompressor=threshold=-18dB:ratio=2:attack=10:release=150,loudnorm=I=-16:TP=-1.5:LRA=11','-c:a','aac','-b:a','160k','-movflags','+faststart',str(dst)]
    subprocess.run(cmd,check=True,capture_output=True)
    sub.unlink(missing_ok=True)
def process_job(row):
    s=store(); bucket=os.environ['S3_BUCKET']
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)/'source.mp4'; s.download_file(bucket,row['object_key'],str(src)); candidates,trans=analyze(src,row['source_id'])
        for a,b,score,signals,hook,tx in candidates[:8]:
            cid=str(uuid.uuid4()); out=Path(td)/f'{cid}.mp4'; render_clip(src,out,a,b,hook,trans); key=f'clips/{cid}.mp4'; s.upload_file(str(out),bucket,key,ExtraArgs={'ContentType':'video/mp4'})
            with engine.begin() as c: c.execute(text('INSERT INTO clip(id,job_id,filename,object_key,start,"end",score,signals,hook,transcript,created_at,approved) VALUES(:id,:jid,:f,:key,:a,:b,:score,:signals,:hook,:tx,:now,false)'),{'id':cid,'jid':row['id'],'f':out.name,'key':key,'a':a,'b':b,'score':score,'signals':json.dumps(signals),'hook':hook,'tx':tx,'now':datetime.now(timezone.utc)})

def work_jobs():
    with engine.begin() as c:
        row=c.execute(text("SELECT id,source_id,source_name,object_key FROM job WHERE status='queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED")).mappings().first()
        if not row: return
        c.execute(text("UPDATE job SET status='processing' WHERE id=:id"),{'id':row['id']})
    try:
        process_job(row)
        with engine.begin() as c: c.execute(text("UPDATE job SET status='complete' WHERE id=:id"),{'id':row['id']})
        log.info('Processed authorised job %s',row['id'])
    except Exception as e:
        log.exception('Job failed')
        with engine.begin() as c: c.execute(text("UPDATE job SET status='failed',error=:e WHERE id=:id"),{'id':row['id'],'e':str(e)[:4000]})
def main():
    if not s3ready(): log.warning('S3-compatible storage is not configured; creator ingest and processing will remain unavailable.')
    last=0
    while True:
        now=time.time()
        if now-last>=int(os.getenv('DISCOVERY_INTERVAL_SECONDS','300')):
            try: scan()
            except Exception: log.exception('Discovery scan failed')
            last=now
        if s3ready():
            try: work_jobs()
            except Exception: log.exception('Worker loop error')
        time.sleep(10)
if __name__=='__main__': main()
