function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===`Bearer ${env.DASHBOARD_TOKEN}`)}
async function ensureSources(db){
  await db.prepare(`CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    creator_name TEXT NOT NULL,
    channel_url TEXT,
    permission_confirmed INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
  )`).run();
  const cols=await db.prepare('PRAGMA table_info(sources)').all();
  const names=new Set((cols.results||[]).map(c=>c.name));
  const migrations=[
    ['ingest_modes',"ALTER TABLE sources ADD COLUMN ingest_modes TEXT NOT NULL DEFAULT 'both'"],
    ['permission_reference','ALTER TABLE sources ADD COLUMN permission_reference TEXT'],
    ['permission_confirmed_at','ALTER TABLE sources ADD COLUMN permission_confirmed_at TEXT']
  ];
  for(const [name,sql] of migrations)if(!names.has(name))await db.prepare(sql).run();
}
function validUrl(value){try{const u=new URL(value);return u.protocol==='https:'||u.protocol==='http:'}catch{return false}}
export async function onRequestGet({request,env}){
  if(!authorised(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  await ensureSources(env.DB);
  const {results=[]}=await env.DB.prepare('SELECT id,platform,creator_name,channel_url,permission_confirmed,enabled,ingest_modes,permission_reference,permission_confirmed_at,created_at FROM sources ORDER BY created_at DESC').all();
  return Response.json({sources:results});
}
export async function onRequestPost({request,env}){
  if(!authorised(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body;try{body=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  const creator=String(body.creator_name||'').trim();
  const platform=String(body.platform||'').trim();
  const url=String(body.channel_url||'').trim();
  const modes=String(body.ingest_modes||'both');
  const reference=String(body.permission_reference||'').trim();
  if(!creator||creator.length>100)return Response.json({error:'Enter a creator name (maximum 100 characters).'}, {status:400});
  if(!['youtube','twitch','kick','other'].includes(platform))return Response.json({error:'Choose a supported platform.'},{status:400});
  if(url&&!validUrl(url))return Response.json({error:'Source URL must be a valid HTTP or HTTPS link.'},{status:400});
  if(!['vod','file','both'].includes(modes))return Response.json({error:'Choose VOD, direct file, or both.'},{status:400});
  if(body.permission_confirmed!==true)return Response.json({error:'Explicit creator authorisation must be confirmed before adding a source.'},{status:403});
  if(reference.length>500)return Response.json({error:'Permission reference is too long.'},{status:400});
  await ensureSources(env.DB);
  const id=crypto.randomUUID();
  await env.DB.prepare('INSERT INTO sources (id,platform,creator_name,channel_url,permission_confirmed,enabled,ingest_modes,permission_reference,permission_confirmed_at) VALUES (?,?,?,?,1,1,?,?,CURRENT_TIMESTAMP)').bind(id,platform,creator,url||null,modes,reference||null).run();
  return Response.json({ok:true,source:{id,platform,creator_name:creator,channel_url:url||null,permission_confirmed:1,enabled:1,ingest_modes:modes,permission_reference:reference||null}},{status:201});
}