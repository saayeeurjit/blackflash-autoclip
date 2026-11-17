function authorised(request,env){return Boolean(env.DASHBOARD_TOKEN && request.headers.get('Authorization')===`Bearer ${env.DASHBOARD_TOKEN}`)}
export async function onRequestPatch({request,env,params}){
  if(!authorised(request,env))return Response.json({error:'Dashboard key required.'},{status:401});
  if(!env.DB)return Response.json({error:'D1 binding DB is missing.'},{status:503});
  let body;try{body=await request.json()}catch{return Response.json({error:'Invalid JSON.'},{status:400})}
  if(typeof body.enabled!=='boolean')return Response.json({error:'Set enabled to true or false.'},{status:400});
  const result=body.enabled
    ? await env.DB.prepare('UPDATE sources SET enabled=1 WHERE id=? AND permission_confirmed=1').bind(params.id).run()
    : await env.DB.prepare('UPDATE sources SET enabled=0 WHERE id=?').bind(params.id).run();
  if(!result.meta?.changes)return Response.json({error:'Source not found or creator authorisation is not confirmed.'},{status:404});
  return Response.json({ok:true,enabled:body.enabled});
}