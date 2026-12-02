import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {open,root,here} from './browser-retest.mjs';

const out=path.join(root,'TMS AHORA SI/QA_CAMBIOS/RETEST_REPARTO_2026-12-02');
const fixture=JSON.parse(await fs.readFile(path.join(out,'fixture.json'),'utf8'));
const country='525b9e1d-3fa8-5a62-9cdf-ccccd988367b';
const label=process.argv[2]??'reparto-final-01';
const x=await open('admin',label,'/liquidaciones');
const {page,context,report}=x;
const sha=s=>createHash('sha256').update(s).digest('hex');
const results=[];
const screenshot=async name=>{
 await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});
 await fs.writeFile(path.join(out,name+'.txt'),await page.locator('body').innerText());
};
let failure;
try{
 // El retest no permite escrituras financieras, marcas, edición ni emisiones.
 await context.route('**/api/**',async route=>{
  const r=route.request(), u=new URL(r.url());
  if(['GET','HEAD','OPTIONS'].includes(r.method())||u.pathname==='/api/tarifas/batch'||u.pathname==='/api/v1/audit/events')return route.continue();
  report.checks.push({blockedUnexpectedWrite:{method:r.method(),path:u.pathname}});
  await route.abort('blockedbyclient');
 });
 const sourcePaths=['src/pages/liquidaciones/components/CalculationSidebar.tsx','src/components/tarifas/breakdown/AllocationBlock.tsx','src/lib/tarifas/tripSettlement.ts'];
 const version=[];
 for(const p of sourcePaths){
  const raw=await (await page.request.get('http://localhost:3007/'+p+'?raw')).text();
  const match=raw.match(/^export default ("(?:[^"\\]|\\.)*")/);
  if(!match)throw Error('No se pudo atribuir fuente servida '+p);
  const served=JSON.parse(match[1]);
  const committed=execFileSync('git',['-C',path.join(root,'TMS AHORA SI/.test/cierre-20261202'),'show',fixture.base+':'+p],{encoding:'utf8'});
  const equal=served.replaceAll('\r\n','\n')===committed.replaceAll('\r\n','\n');
  version.push({path:p,servedSha256:sha(served),matchesCommit:equal});
  if(!equal)throw Error('Fuente servida distinta a base '+p);
 }
 await fs.writeFile(path.join(out,'served-version.json'),JSON.stringify({base:fixture.base,url:'http://localhost:3007',at:new Date().toISOString(),files:version},null,2));
 async function listing(){
  await page.goto('http://localhost:3007/liquidaciones');
  const select=page.locator('select').filter({has:page.locator('option[value="'+country+'"]')});
  await select.selectOption(country);
  await page.getByText(fixture.cases.valid.number,{exact:true}).waitFor({timeout:30000});
 }
 async function modal(number){
  const row=page.getByRole('row').filter({hasText:number});
  await row.getByRole('button',{name:/Liquidar$/}).click();
  return page.getByRole('dialog');
 }
 async function calculation(id){
  return page.evaluate(async id=>{
   const {calculateTrip}=await import('/src/lib/tarifas/tripSettlement.ts');
   const r=await calculateTrip(id,undefined,{fresh:true});
   if(r.status!=='ok')return r;
   const c=r.calculation;
   return {status:r.status,orders:c.orders.length,ordersReadError:c.ordersReadError,allocation:c.result.allocation,blocking:c.blockingIssues,notLiquidableReason:c.notLiquidableReason};
  },id);
 }
 await listing();
 await screenshot('00-listado');
 let dialog=await modal(fixture.cases.valid.number);
 await dialog.getByText('Reparto por casa comercial',{exact:true}).waitFor();
 await dialog.getByText('QA casa USD',{exact:false}).waitFor();
 const valid=await calculation(fixture.cases.valid.route);
 if(valid.status!=='ok'||valid.orders!==1||!valid.allocation||valid.blocking.length)throw Error('Caso válido inconsistente');
 const cargo=report.network.find(r=>new URL(r.url).pathname==='/api/tarifas/tarifas_v_viaje_pedidos'&&decodeURIComponent(r.url).includes(fixture.cases.valid.route));
 if(!cargo||cargo.status!==200)throw Error('No se observó lectura real de mercancía');
 results.push({case:'valid',...valid,cargoRequest:cargo,emitDisabled:await dialog.getByRole('button',{name:/Emitir liquidación$/}).isDisabled()});
 await screenshot('01-valido');
 await dialog.getByRole('button',{name:'Cancelar',exact:true}).click();
 // Contexto nuevo de cálculo mediante navegación completa; solo se retiene el GET observado.
 await listing();
 let release, seen;
 const gate=new Promise(resolve=>release=resolve), arrived=new Promise(resolve=>seen=resolve);
 const exact=url=>{const u=new URL(url);return u.pathname==='/api/tarifas/tarifas_v_viaje_pedidos'&&decodeURIComponent(u.search).includes(fixture.cases.valid.route);};
 const retained=[];
 const delay=route=>{
  const task=(async()=>{seen();await gate;await route.continue();})();
  retained.push(task);
  return task;
 };
 await page.route(exact,delay);
 try{
  dialog=await modal(fixture.cases.valid.number);
  await Promise.race([arrived,new Promise((_,reject)=>setTimeout(()=>reject(Error('GET no retenido')),15000))]);
  await dialog.locator('.animate-spin').first().waitFor();
  const text=await dialog.innerText();
  if(text.includes('El viaje no tiene pedidos cargados'))throw Error('Falso vacío durante carga');
  results.push({case:'loading',retainedPath:new URL(cargo.url).pathname,skeletonVisible:true,falseEmpty:false});
  await screenshot('02-carga');
 }finally{release();await Promise.all(retained);await page.unroute(exact,delay);}
 await dialog.getByText('QA casa USD',{exact:false}).waitFor();
 await screenshot('03-carga-recuperada');
 await dialog.getByRole('button',{name:'Cancelar',exact:true}).click();
 await listing();
 const error=route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'QA_REPARTO_LECTURA_503'})});
 await page.route(exact,error);
 try{
  dialog=await modal(fixture.cases.valid.number);
  await dialog.getByText('No se pudieron leer los pedidos del viaje: el reparto no está disponible. Vuelve a cargar el cálculo.',{exact:true}).waitFor();
  results.push({case:'error',httpStatus:503,path:new URL(cargo.url).pathname,text:await dialog.innerText(),emitDisabled:await dialog.getByRole('button',{name:/Emitir liquidación$/}).isDisabled()});
  await screenshot('04-error');
 }finally{await page.unroute(exact,error);}
 await page.reload();
 await listing();
 dialog=await modal(fixture.cases.valid.number);
 await dialog.getByText('QA casa USD',{exact:false}).waitFor();
 results.push({case:'recovery',...(await calculation(fixture.cases.valid.route))});
 await screenshot('05-recuperacion');
 await dialog.getByRole('button',{name:'Cancelar',exact:true}).click();
 dialog=await modal('QA-CIERRE-REPARTO-EMPTY');
 await dialog.getByText('El viaje no tiene pedidos cargados: no se puede repartir por casa comercial.',{exact:true}).waitFor();
 const empty=await calculation('52de1d8d-ed74-5102-a82e-d0d13e6aba79');
 if(empty.status!=='ok'||empty.orders!==0||empty.ordersReadError)throw Error('Vacío no acreditado');
 results.push({case:'empty',...empty,emitDisabled:await dialog.getByRole('button',{name:/Emitir liquidación$/}).isDisabled()});
 await screenshot('06-vacio');
 await dialog.getByRole('button',{name:'Cancelar',exact:true}).click();
 dialog=await modal(fixture.cases.tendering.number);
 await dialog.getByText('El reparto no está disponible: revisa los requisitos indicados para calcular el viaje.',{exact:true}).waitFor();
 const blocked=await calculation(fixture.cases.tendering.route);
 const disabled=await dialog.getByRole('button',{name:/Emitir liquidación$/}).isDisabled();
 if(blocked.status!=='ok'||blocked.orders!==1||blocked.allocation!==null||!blocked.blocking.some(b=>b.code==='BASE_NO_DEFINIDA')||!disabled)throw Error('Bloqueo legítimo no demostrado');
 results.push({case:'missing-requirement',...blocked,emitDisabled:disabled,text:await dialog.innerText()});
 await screenshot('07-requisito');
 await dialog.getByRole('button',{name:/Ver más: pedidos/}).click();
 await screenshot('08-requisito-pedidos');
 report.checks.push({casesPassed:results.map(r=>r.case),emitClicked:false});
}catch(e){failure=e;await screenshot('failure').catch(()=>{});}
finally{
 await fs.writeFile(path.join(out,'ui-results.json'),JSON.stringify({at:new Date().toISOString(),actor:'admin',base:fixture.base,results,error:failure?.stack,emitClicked:false},null,2));
 await x.finish(failure);
 await fs.copyFile(path.join(here,label+'-report.json'),path.join(out,'network.json'));
}
if(failure)throw failure;
console.log(JSON.stringify({passed:results.map(r=>r.case),emitClicked:false}));
