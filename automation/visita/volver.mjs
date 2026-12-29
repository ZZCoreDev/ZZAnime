// 30/12/2026 (Robin: «Haz las 5»): volver a una versión anterior de la web desde el editor. Solo a una de las últimas que ya han
// estado puestas. Se pone, se visita y, si no funciona, vuelve la de antes. No toca los datos de nadie: solo cambia la página.
import {DAY,remember,shelf} from './mira.mjs';
const ID=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
/** Returns the memory with `back` = {at,to,ok,text}: what Robin reads in the editor. */
export async function goBack({cf,visit,memory={},to,now=Date.now,wait=ms=>new Promise(r=>setTimeout(r,ms))}){
 const say=(ok,text,extra={})=>({...remember({good:memory.good,at:memory.at},memory,0,now()),...extra,back:{at:now(),to:ID.test(to||'')?to:'',ok,text}});
 if(!ID.test(to||''))return say(false,'No se ha cambiado nada: la versión pedida no es válida.');
 let list,before;try{list=await cf.list();before=await cf.live();}catch{return say(false,'No se ha cambiado nada: Cloudflare no contesta.');}
 if(!before)return say(false,'No se ha cambiado nada: no se sabe qué versión está puesta ahora.');
 if(to===before)return say(true,'Esa versión ya estaba puesta.');
 if(!list.some(x=>x.v===to&&now()-x.at<30*DAY))return say(false,'No se ha cambiado nada: esa versión no está entre las últimas.');
 // Two bad visits, a minute apart. Not being able to look is not a good visit either: Robin's web never stays with one nobody has seen.
 const works=async()=>{for(let i=0;i<3;i++){const bad=await visit().catch(()=>['lectura']);if(!bad.length)return '';if(i===2)return bad.includes('lectura')?'no se ha podido comprobar':bad.join('; ');await wait(60000);}};
 try{await cf.put(to,'Vuelta pedida desde el editor');}catch{return say(false,'No se ha cambiado nada: Cloudflare no ha dejado poner esa versión.');}
 await wait(30000);const bad=await works();
 if(!bad){const kept=say(true,'Hecho: esa versión está puesta y pasa la visita.',{good:to,at:now()});return {...kept,web:shelf(list,to,kept,memory,now())};}
 let live='';try{live=await cf.live();}catch{}
 if(live&&live!==to)return say(false,'Mientras se comprobaba se ha publicado otra versión, que es la que queda puesta.');
 try{await cf.put(before,'Vuelta pedida desde el editor: no funcionaba, se deja la que había');}catch{return say(false,'Esa versión no funciona ('+bad+') y Cloudflare no ha dejado volver a la que había. Inténtalo otra vez con la más nueva.');}
 return say(false,'Esa versión no funciona ahora ('+bad+'): he dejado puesta la que había.');}
