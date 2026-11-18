#!/usr/bin/env python3
"""Creator-authorised Google Drive VOD -> ranked 9:16 Shorts drafts.
Never downloads channel URLs, records live streams, deletes originals, or publishes.
"""
import json, os, re, subprocess, tempfile, uuid
from pathlib import Path
import requests
import numpy as np

API=os.environ["DASHBOARD_URL"].rstrip("/")
TOKEN=os.environ["DASHBOARD_TOKEN"]
CLIENT=os.environ["GOOGLE_CLIENT_ID"]
SECRET=os.environ["GOOGLE_CLIENT_SECRET"]
PRIMARY_REFRESH=os.environ["GOOGLE_PRIMARY_REFRESH_TOKEN"]
PRIMARY_FOLDER=os.environ["GOOGLE_PRIMARY_OUTPUT_FOLDER_ID"]
BACKUP_REFRESH=os.getenv("GOOGLE_BACKUP_REFRESH_TOKEN","")
BACKUP_FOLDER=os.getenv("GOOGLE_BACKUP_OUTPUT_FOLDER_ID","")
MAX_SOURCE=int(os.getenv("MAX_SOURCE_GB","4"))*1024**3

def api(path,method="GET",payload=None):
    r=requests.request(method,API+path,headers={"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json"},json=payload,timeout=60)
    r.raise_for_status()
    return r.json()

def google_token(refresh):
    r=requests.post("https://oauth2.googleapis.com/token",data={"client_id":CLIENT,"client_secret":SECRET,"refresh_token":refresh,"grant_type":"refresh_token"},timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]

def drive_get(token,url,**kwargs):
    r=requests.get(url,headers={"Authorization":"Bearer "+token},timeout=180,**kwargs)
    r.raise_for_status()
    return r

def drive_meta(token,file_id):
    return drive_get(token,"https://www.googleapis.com/drive/v3/files/"+file_id,params={"fields":"id,name,mimeType,size","supportsAllDrives":"true"}).json()

def quota_ok(token,size):
    data=drive_get(token,"https://www.googleapis.com/drive/v3/about",params={"fields":"storageQuota"}).json().get("storageQuota",{})
    limit=int(data.get("limit") or 0)
    used=int(data.get("usage") or 0)
    return not limit or limit-used>=size+25*1024*1024

def upload_drive(token,folder,path,name):
    meta={"name":name,"mimeType":"video/mp4","parents":[folder]}
    init=requests.post("https://www.googleapis.com/upload/drive/v3/files",params={"uploadType":"resumable","fields":"id,name,webViewLink","supportsAllDrives":"true"},headers={"Authorization":"Bearer "+token,"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(path.stat().st_size)},json=meta,timeout=30)
    init.raise_for_status()
    location=init.headers.get("Location")
    if not location:
        raise RuntimeError("Google Drive did not return a resumable upload URL.")
    with path.open("rb") as f:
        result=requests.put(location,data=f,headers={"Content-Type":"video/mp4","Content-Length":str(path.stat().st_size)},timeout=180)
    result.raise_for_status()
    return result.json()

def upload_with_overflow(path,name):
    primary=google_token(PRIMARY_REFRESH)
    if quota_ok(primary,path.stat().st_size):
        try:
            return upload_drive(primary,PRIMARY_FOLDER,path,name),"primary"
        except requests.HTTPError as e:
            if e.response is None or e.response.status_code not in (403,507) or "storageQuotaExceeded" not in e.response.text:
                raise
    if not BACKUP_REFRESH or not BACKUP_FOLDER:
        raise RuntimeError("Primary Drive is full or rejected the upload, and backup Drive is not configured. Nothing was split or deleted.")
    backup=google_token(BACKUP_REFRESH)
    if not quota_ok(backup,path.stat().st_size):
        raise RuntimeError("Both Drive accounts lack enough free space. Processing paused; no original was deleted.")
    return upload_drive(backup,BACKUP_FOLDER,path,name),"backup"

def download_input(token,file_id,dst):
    meta=drive_meta(token,file_id)
    if not meta.get("mimeType","").startswith("video/"):
        raise RuntimeError("The selected Drive file is not a video.")
    size=int(meta.get("size") or 0)
    if size<=0 or size>MAX_SOURCE:
        raise RuntimeError("Source file is empty or exceeds MAX_SOURCE_GB.")
    url="https://www.googleapis.com/drive/v3/files/"+file_id
    with drive_get(token,url,params={"alt":"media","supportsAllDrives":"true"},stream=True) as r, dst.open("wb") as f:
        for chunk in r.iter_content(1024*1024):
            if chunk:
                f.write(chunk)
    if dst.stat().st_size!=size:
        raise RuntimeError("Downloaded file size does not match Drive metadata.")
    return meta

def probe(path):
    raw=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,width,height","-of","json",str(path)])
    data=json.loads(raw)
    streams=data.get("streams",[])
    if not any(x.get("codec_type")=="video" for x in streams):
        raise RuntimeError("No video stream found.")
    if not any(x.get("codec_type")=="audio" for x in streams):
        raise RuntimeError("Source has no audio track.")
    duration=float(data.get("format",{}).get("duration") or 0)
    if duration<20:
        raise RuntimeError("Video is shorter than 20 seconds.")
    return duration

def audio_peaks(path):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-vn","-ac","1","-ar","8000","-f","s16le","-"],stderr=subprocess.DEVNULL)
    samples=np.frombuffer(raw,dtype="<i2").astype(np.float32)
    chunk=8000
    rms=np.array([float(np.sqrt(np.mean(samples[i:i+chunk]**2))) for i in range(0,len(samples),chunk) if len(samples[i:i+chunk])>0])
    if len(rms)<2:
        return []
    threshold=max(float(np.median(rms)+0.8*np.std(rms)),float(np.percentile(rms,80))*1.08)
    return [float(i) for i,v in enumerate(rms) if v>=threshold and v>150]

def scene_changes(path):
    cmd=["ffmpeg","-hide_banner","-i",str(path),"-vf",r"select=gt(scene\,0.30),showinfo","-an","-f","null","-"]
    p=subprocess.run(cmd,capture_output=True,text=True)
    return [float(x) for x in re.findall(r"pts_time:([0-9.]+)",p.stderr)]

def transcribe(path):
    try:
        from faster_whisper import WhisperModel
        model=WhisperModel("tiny",device="cpu",compute_type="int8")
        segments,_=model.transcribe(str(path),vad_filter=True,word_timestamps=False)
        return [{"start":float(s.start),"end":float(s.end),"text":s.text.strip()} for s in segments if s.text.strip()]
    except Exception as e:
        print("Transcription skipped:",type(e).__name__)
        return []

def candidates(duration,peaks,scenes,segments):
    moments=[]
    for t in peaks+scenes:
        start=max(0.0,t-10.0)
        end=min(duration,start+38.0)
        if end-start>=18:
            moments.append((start,end))
    moments.sort()
    merged=[]
    for a,b in moments:
        if merged and a<=merged[-1][1]+5:
            merged[-1]=(merged[-1][0],min(duration,max(merged[-1][1],b)))
        else:
            merged.append((a,b))
    if not merged:
        start=max(0.0,min(duration-35,duration*0.55-17.5))
        merged=[(start,min(duration,start+35))]
    ranked=[]
    for a,b in merged:
        energy=sum(1 for p in peaks if a<=p<=b)
        cuts=sum(1 for p in scenes if a<=p<=b)
        tx=" ".join(s["text"] for s in segments if s["end"]>=a and s["start"]<=b)
        reaction=bool(re.search(r"\b(what|no way|oh my|insane|bro|wow|let'?s go|unbelievable|crazy|holy)\b",tx,re.I))
        score=min(99,round(35+energy*3+cuts*2+(8 if reaction else 0),1))
        ranked.append((score,a,b,tx))
    ranked.sort(reverse=True)
    chosen=[]
    for score,a,b,tx in ranked:
        if all(b<=x[2] or a>=x[3] for x in chosen):
            chosen.append((score,a,b,tx))
        if len(chosen)>=5:
            break
    return chosen

def hook_for(text):
    t=text.lower()
    if any(x in t for x in ("no way","what","oh my","holy","insane")):
        return "WAIT… DID THAT JUST HAPPEN?"
    if any(x in t for x in ("let's go","lets go","unbelievable")):
        return "THIS GOT OUT OF CONTROL"
    if any(x in t for x in ("bro","crazy","wow")):
        return "YOU NEED TO SEE THIS"
    return "GTA VI JUST GOT WILD"

def write_srt(segments,a,b,path):
    def stamp(t):
        ms=int(max(0,t)*1000)
        return f"{ms//3600000:02}:{(ms%3600000)//60000:02}:{(ms%60000)//1000:02},{ms%1000:03}"
    lines=[]
    n=1
    for seg in segments:
        st=max(a,seg["start"])
        en=min(b,seg["end"])
        if en<=st:
            continue
        lines.extend([str(n),f"{stamp(st-a)} --> {stamp(en-a)}",seg["text"],""])
        n+=1
    path.write_text(chr(10).join(lines),encoding="utf-8")
    return bool(lines)

def render(src,out,a,b,hook,segments):
    sub=out.with_suffix(".srt")
    has_sub=write_srt(segments,a,b,sub)
    safe=hook.replace(chr(92),chr(92)*2).replace(":",chr(92)+":").replace("'",chr(92)+"'")
    vf=("split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:10,eq=brightness=-0.22[blur];"
        "[fg]scale=1020:1420:force_original_aspect_ratio=decrease,pad=1020:1420:(ow-iw)/2:(oh-ih)/2[fit];"
        "[blur][fit]overlay=(W-w)/2:(H-h)/2+70,"
        f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{safe}':fontsize=62:fontcolor=white:borderw=5:bordercolor=black:x=(w-text_w)/2:y=105:box=1:boxcolor=black@0.52:boxborderw=18")
    if has_sub:
        subpath=str(sub).replace(chr(92),"/").replace(":",chr(92)+":")
        vf+=",subtitles="+subpath+":force_style='FontName=DejaVu Sans,FontSize=21,Bold=1,Outline=3,Shadow=1,Alignment=2,MarginV=240'"
    vf+=",format=yuv420p"
    cmd=["ffmpeg","-y","-ss",str(a),"-i",str(src),"-t",str(b-a),"-vf",vf,"-r","30","-c:v","libx264","-preset","veryfast","-crf","19","-af","loudnorm=I=-16:TP=-1.5:LRA=11","-c:a","aac","-b:a","160k","-movflags","+faststart",str(out)]
    subprocess.run(cmd,check=True,capture_output=True)
    sub.unlink(missing_ok=True)
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,width,height","-of","json",str(out)]))
    video=next(x for x in info["streams"] if x.get("codec_type")=="video")
    duration=float(info["format"]["duration"])
    if (video.get("width"),video.get("height"))!=(1080,1920):
        raise RuntimeError("QC failed: output is not exact 1080x1920.")
    if not 15<=duration<=45 or out.stat().st_size<100000:
        raise RuntimeError("QC failed: duration or file size outside accepted range.")
    if not any(x.get("codec_type")=="audio" for x in info["streams"]):
        raise RuntimeError("QC failed: source audio missing.")
    return duration

def main():
    requested=os.getenv("JOB_ID","").strip()
    job=api("/api/jobs/next","POST",{"job_id":requested} if requested else {}).get("job")
    if not job:
        print("No queued authorised VOD job.")
        return
    jid=job["id"]
    uploaded=0
    try:
        input_token=google_token(PRIMARY_REFRESH)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            source=root/"source-video"
            download_input(input_token,job["drive_file_id"],source)
            duration=probe(source)
            peaks=audio_peaks(source)
            scenes=scene_changes(source)
            segments=transcribe(source)
            picks=candidates(duration,peaks,scenes,segments)
            if not picks:
                raise RuntimeError("No usable moments passed candidate analysis.")
            for index,(score,a,b,tx) in enumerate(picks,1):
                cid=str(uuid.uuid4())
                out=root/(cid+".mp4")
                hook=hook_for(tx)
                clip_duration=render(source,out,a,b,hook,segments)
                drive,account=upload_with_overflow(out,f"BlackFlash_{job['creator_name']}_{index:02d}_{cid[:8]}.mp4")
                url=drive.get("webViewLink") or "https://drive.google.com/file/d/"+drive["id"]+"/view"
                api("/api/clips","POST",{"id":cid,"title":hook,"source_name":job["creator_name"],"source_url":"https://drive.google.com/file/d/"+job["drive_file_id"]+"/view","duration_seconds":clip_duration,"score":score,"drive_file_id":drive["id"],"drive_url":url})
                uploaded+=1
                print(f"Uploaded draft {index} to {account}: {url}")
        api("/api/jobs/"+jid,"PATCH",{"status":"complete","output_count":uploaded})
        print(f"Job {jid} complete: {uploaded} Shorts drafts. Original source retained.")
    except Exception as exc:
        try:
            api("/api/jobs/"+jid,"PATCH",{"status":"failed","output_count":uploaded,"error":str(exc)})
        except Exception:
            pass
        raise

if __name__=="__main__":
    main()
