function ok(req,env){return Boolean(env.DASHBOARD_TOKEN && req.headers.get('Authorization')===\`Bearer \${env.DASHBOARD_TOKEN}\`)}
async function ensure(db){await db.prepare("CREATE TABLE IF NOT EXISTS clips (id TEXT PRIMARY KEY,title TEXT NOT NULL,source_name TEXT,source_url TEXT,duration_seconds REAL,score REAL DEFAULT 0,status TEXT NOT NULL DEFAULT 'review' CHECK(status IN ('review','approved','rejected')),drive_file_id TEXT,drive_url TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)").run()}
export async function onRequestGet({request,env}){
  if(!ok(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  await ensure(env.DB);
  const {results=[]}=await env.DB.prepare('SELECT id,title,source_name,duration_seconds,score,status,drive_file_id,drive_url,created_at FROM clips ORDER BY created_at DESC LIMIT 100').all();
  return Response.json({clips:results});
}
export async function onRequestPost({request,env}){
  if(!ok(request,env))return Response.json({error:'Worker authentication failed.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let b;try{b=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  const id=String(b.id||''),title=String(b.title||''),creator=String(b.source_name||''),driveId=String(b.drive_file_id||''),url=String(b.drive_url||'');
  if(!/^[A-Za-z0-9_-]{10,80}$/.test(id)||!title||!driveId||!/^https:\/\/drive\.google\.com\//.test(url))return Response.json({error:'Invalid clip record.'},{status:400});
  await ensure(env.DB);
  await env.DB.prepare("INSERT OR IGNORE INTO clips (id,title,source_name,source_url,duration_seconds,score,status,drive_file_id,drive_url) VALUES (?,?,?,?,?,?,'review',?,?)").bind(id,title,creator,String(b.source_url||''),Math.max(0,Number(b.duration_seconds)||0),Math.max(0,Math.min(100,Number(b.score)||0)),driveId,url).run();
  return Response.json({ok:true,id});
}