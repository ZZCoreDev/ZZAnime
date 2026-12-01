// 01/12/2026 (Robin: «versión mínima en los servidores»). The editor's required version (Ajustes de la app →
// minVersion, the same the official apps already obey) is now also checked here: an app below it gets no data, so a copy
// built from an old version stops working at every update. Apps from mobile 240 / TV 244 send X-ZZ-App ("m240",
// "t244"). Requests without it (official apps up to mobile 239 / TV 243, or anything else) pass only while one of the
// two required versions is still at or below those last versions without the header. Any failure reading the setting
// lets the request through (an outage must never leave the official app without links).
export const LEGACY={mobile:239,tv:243};
const TTL=10*60000;
let cached={at:0,min:null};
/** {mobile, tv} required versions (0 = none), cached 10 minutes; null when unknown. */
export async function requiredVersions(fetcher,supabase,key,now=Date.now()){
 if(cached.min&&now-cached.at<TTL)return cached.min;
 try{const r=await fetcher(supabase+'/rest/v1/rpc/zz_editor_app_public',{method:'POST',headers:{apikey:key,'Content-Type':'application/json'},body:'{}'});
  if(!r.ok)return cached.min;const d=await r.json(),m=d&&d.body&&d.body.minVersion;
  const pick=v=>Number.isSafeInteger(v)&&v>0&&v<1000000?v:0;
  cached={at:now,min:{mobile:pick(m&&m.mobile),tv:pick(m&&m.tv)}};return cached.min;
 }catch{return cached.min;}
}
/** true when this request may get data with these required versions. */
export function versionAllows(request,min){
 if(!min)return true;const mm=min.mobile||0,mt=min.tv||0;if(!mm&&!mt)return true;
 const h=String(request.headers.get('X-ZZ-App')||''),m=/^([mt])([0-9]{1,6})$/.exec(h);
 if(m)return Number(m[2])>=(m[1]==='m'?mm:mt);
 if(h)return false; // a malformed value is never an official app
 return mm<=LEGACY.mobile||mt<=LEGACY.tv;
}
export function resetVersionCache(){cached={at:0,min:null};}
