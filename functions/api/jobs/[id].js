function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===\`Bearer \${env.DASHBOARD_TOKEN}\`)}
export async function onRequestPatch({request,env,params}){
  if(!authorised(request,env))return Response.json({error:'Worker authentication failed.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body;try{body=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  const status=String(body.status||'');
  if(!['complete','failed'].includes(status))return Response.json({error:'Status must be complete or failed.'},{status:400});
  const count=Math.max(0,Math.min(20,Number(body.output_count)||0));
  const error=String(body.error||'').slice(0,1000);
  const result=await env.DB.prepare('UPDATE jobs SET status=?,output_count=?,error=?,updated_at=CURRENT_TIMESTAMP WHERE id=?').bind(status,count,status==='failed'?error:null,params.id).run();
  if(!result.meta?.changes)return Response.json({error:'Job not found.'},{status:404});
  return Response.json({ok:true,status,output_count:count});
}