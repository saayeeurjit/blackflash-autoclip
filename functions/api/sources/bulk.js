function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===`Bearer ${env.DASHBOARD_TOKEN}`)}
async function ensureSources(db){
  await db.prepare(`CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, platform TEXT NOT NULL, creator_name TEXT NOT NULL, channel_url TEXT, permission_confirmed INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)`).run();
  const cols=await db.prepare('PRAGMA table_info(sources)').all();
  const names=new Set((cols.results||[]).map(c=>c.name));
  for(const [name,sql] of [['ingest_modes',"ALTER TABLE sources ADD COLUMN ingest_modes TEXT NOT NULL DEFAULT 'both'"],['permission_reference','ALTER TABLE sources ADD COLUMN permission_reference TEXT'],['permission_confirmed_at','ALTER TABLE sources ADD COLUMN permission_confirmed_at TEXT']]) if(!names.has(name)) await db.prepare(sql).run();
}
export async function onRequestPost({request,env}){
  if(!authorised(request,env)) return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB) return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body; try{body=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  if(body.confirm_batch!==true || !Array.isArray(body.creators) || body.creators.length!==33) return Response.json({error:'Batch confirmation required; expected exactly 33 creator records.'},{status:400});
  await ensureSources(env.DB); let added=0, skipped=0;
  for(const c of body.creators){
    const platform=String(c.platform||''), name=String(c.creator_name||'').trim(), url=String(c.channel_url||'').trim();
    if(!['youtube','twitch'].includes(platform)||!name||name.length>100||!/^https:\/\/(www\.)?(youtube\.com|twitch\.tv)\//i.test(url)) return Response.json({error:'Invalid creator record in batch.'},{status:400});
    const existing=await env.DB.prepare('SELECT id FROM sources WHERE platform=? AND lower(channel_url)=lower(?) LIMIT 1').bind(platform,url).first();
    if(existing){skipped++;continue;}
    await env.DB.prepare("INSERT INTO sources (id,platform,creator_name,channel_url,permission_confirmed,enabled,ingest_modes,permission_reference,permission_confirmed_at) VALUES (?,?,?,?,1,1,'vod',?,CURRENT_TIMESTAMP)").bind(crypto.randomUUID(),platform,name,url,'User attestation dated 2026-11-18: user states creator permission was granted; individual written evidence not attached to this record.').run();
    added++;
  }
  return Response.json({ok:true,added,skipped,total:33,permission_basis:'user_attested',ingest_modes:'vod'});
}