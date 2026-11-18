function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===\`Bearer \${env.DASHBOARD_TOKEN}\`)}
async function ensure(db){
  await db.prepare(\`CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, source_id TEXT NOT NULL, drive_file_id TEXT NOT NULL,
    title TEXT NOT NULL, creator_name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
    error TEXT, output_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
  )\`).run();
  await db.prepare('CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status,created_at)').run();
}
export async function onRequestGet({request,env}){
  if(!authorised(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  await ensure(env.DB);
  const {results=[]}=await env.DB.prepare('SELECT id,source_id,drive_file_id,title,creator_name,status,error,output_count,created_at,updated_at FROM jobs ORDER BY created_at DESC LIMIT 30').all();
  return Response.json({jobs:results});
}
export async function onRequestPost({request,env}){
  if(!authorised(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body;try{body=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  const sourceId=String(body.source_id||'').trim(), fileId=String(body.drive_file_id||'').trim(), title=String(body.title||'').trim();
  if(body.permission_confirmed!==true)return Response.json({error:'Confirm that this exact video file was supplied or authorised by the creator.'},{status:403});
  if(!sourceId||!fileId||!title)return Response.json({error:'Choose a creator, enter a Google Drive file ID, and add a title.'},{status:400});
  if(!/^[A-Za-z0-9_-]{10,200}$/.test(fileId))return Response.json({error:'Enter a Google Drive file ID, not a channel or watch URL.'},{status:400});
  if(title.length>240)return Response.json({error:'Title must be 240 characters or fewer.'},{status:400});
  const source=await env.DB.prepare('SELECT id,creator_name,enabled,permission_confirmed,ingest_modes FROM sources WHERE id=?').bind(sourceId).first();
  if(!source||source.enabled!==1||source.permission_confirmed!==1)return Response.json({error:'This creator is not enabled with a permission record.'},{status:403});
  if(!['vod','both','file'].includes(source.ingest_modes))return Response.json({error:'This creator record does not allow this delivery method.'},{status:403});
  await ensure(env.DB);
  const id=crypto.randomUUID();
  await env.DB.prepare('INSERT INTO jobs (id,source_id,drive_file_id,title,creator_name,status) VALUES (?,?,?,?,?,\\'queued\\')').bind(id,sourceId,fileId,title,source.creator_name).run();
  return Response.json({ok:true,job:{id,title,creator_name:source.creator_name,status:'queued'},message:'Queued. Processing begins when the GitHub Actions worker is configured and runs.'},{status:202});
}