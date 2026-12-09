import assert from 'node:assert/strict';
import {candidates,lookNames,lookCerts,lookCopies,DOMAIN} from './copias.mjs';
const c=candidates();assert.ok(c.includes('zzanime.com')&&c.includes('zz-anime.es')&&!c.includes('zzanime.uk'));assert.ok(c.every(d=>DOMAIN.test(d)));
const fake=set=>({resolveNs:async n=>{if(set.has(n))return ['ns1.x'];throw Object.assign(Error('no'),{code:'ENOTFOUND'});},resolve4:async()=>{throw Error('no');}});
assert.deepEqual(await lookNames(fake(new Set(['zzanime.com','zzanimes.net']))),['zzanime.com','zzanimes.net']);
assert.deepEqual(await lookNames(fake(new Set())),[]);
const now=Date.parse('2026-12-10T12:00:00Z'),reply=b=>async()=>({ok:true,json:async()=>b});
const certs=[{not_before:'2026-12-09T00:00:00',name_value:'*.zzanime-ver.com\nzzanime-ver.com'},{not_before:'2026-12-09T00:00:00',name_value:'zzanime.uk\nwww.zzanime.uk'},
 {not_before:'2026-10-01T00:00:00',name_value:'viejo-zzanime.com'},{not_before:'2026-12-09T00:00:00',name_value:'zzanime-editor.zzcoredev.workers.dev'},{not_before:'2026-12-09T00:00:00',name_value:'<script>.com'}];
assert.deepEqual(await lookCerts(reply(certs),now),['zzanime-ver.com'],'solo lo nuevo y ajeno');
assert.deepEqual(await lookCerts(async()=>({ok:false})),[]);assert.deepEqual(await lookCerts(async()=>{throw Error('caído');}),[]);assert.deepEqual(await lookCerts(reply({no:1})),[]);
const all=await lookCopies(reply([]),fake(new Set(candidates().slice(0,15))));assert.equal(all.length,10,'como mucho 10');
console.log('buscador de copias: correcto');
