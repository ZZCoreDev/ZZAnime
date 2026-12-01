// 01/12/2026: required version also checked by the servers (app_version.mjs).
import assert from 'node:assert/strict';
import {requiredVersions,versionAllows,resetVersionCache,LEGACY} from './app_version.mjs';
const req=h=>({headers:new Map(Object.entries(h||{}))});
const ok=(h,min)=>versionAllows(req(h),min);
// no required version → everything passes
assert.equal(ok({},null),true);assert.equal(ok({},{mobile:0,tv:0}),true);
// today's setting (227/227): new apps above, old official apps without header still pass
assert.equal(ok({'X-ZZ-App':'m240'},{mobile:227,tv:227}),true);
assert.equal(ok({'X-ZZ-App':'t244'},{mobile:227,tv:227}),true);
assert.equal(ok({},{mobile:227,tv:227}),true,'official apps up to 239/243 send nothing');
// raised above the new versions → older apps (and copies of them) get nothing
assert.equal(ok({'X-ZZ-App':'m240'},{mobile:241,tv:245}),false);
assert.equal(ok({'X-ZZ-App':'m241'},{mobile:241,tv:245}),true);
assert.equal(ok({'X-ZZ-App':'t244'},{mobile:241,tv:245}),false);
assert.equal(ok({'X-ZZ-App':'t245'},{mobile:241,tv:245}),true);
// once both required versions pass the last versions without header, no header = no data
assert.equal(ok({},{mobile:LEGACY.mobile+1,tv:LEGACY.tv+1}),false);
assert.equal(ok({},{mobile:LEGACY.mobile+1,tv:LEGACY.tv}),true,'TV still allowed without header');
// malformed values never pass when a version is required
for(const bad of ['240','x240','m','m-1','m240 ','M240','m1234567'])assert.equal(ok({'X-ZZ-App':bad},{mobile:227,tv:227}),false,bad);
// reading the setting: cached, and any failure lets everything through
resetVersionCache();let calls=0;
const good=async()=>{calls++;return {ok:true,json:async()=>({schema:1,body:{minVersion:{mobile:241,tv:245}}})};};
assert.deepEqual(await requiredVersions(good,'https://x','k',1000),{mobile:241,tv:245});
assert.deepEqual(await requiredVersions(good,'https://x','k',2000),{mobile:241,tv:245});assert.equal(calls,1,'cached');
resetVersionCache();
assert.equal(await requiredVersions(async()=>{throw new Error('down');},'https://x','k'),null);
assert.equal(versionAllows(req({}),null),true,'setting unreadable → open');
assert.equal(await requiredVersions(async()=>({ok:false}),'https://x','k'),null);
assert.deepEqual(await requiredVersions(async()=>({ok:true,json:async()=>({body:{minVersion:{mobile:'9',tv:-3}}})}),'https://x','k'),{mobile:0,tv:0},'odd values ignored');
console.log('app_version OK');
