function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===\`Bearer \${env.DASHBOARD_TOKEN}\`)}
export async function onRequestPost({request,env}){
  if(!authorised(request,env))return Response.json({error:'Worker authentication failed.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body={};try{body=await request.json()}catch{}
  let job;
  if(body.job_id){
    job=await env.DB.prepare("UPDATE jobs SET status='processing',updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='queued' RETURNING id,source_id,drive_file_id,title,creator_name").bind(String(body.job_id)).first();
  }else{
    job=await env.DB.prepare("UPDATE jobs SET status='processing',updated_at=CURRENT_TIMESTAMP WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1) AND status='queued' RETURNING id,source_id,drive_file_id,title,creator_name").first();
  }
  return Response.json({job:job||null});
}