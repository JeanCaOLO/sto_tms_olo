import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
export const root=fileURLToPath(new URL('../../',import.meta.url)).replace(/[\\/]$/,'');
export const here=path.join(root,'.test/cierre-20261202');
export const qa=path.join(root,'TMS AHORA SI/QA_CAMBIOS/cierre-20261202');
export const cases=JSON.parse(await fs.readFile(path.join(qa,'tarifas-fixture.json'),'utf8')).cases;
export const fixture=JSON.parse(await fs.readFile(path.join(qa,'closure-fixture.json'),'utf8'));
const {chromium}=createRequire(root+'/TMS AHORA SI/package.json')('@playwright/test');
export async function open(actor,label,route){
 if(!['admin','liquidador'].includes(actor)||!/^[a-z0-9-]+$/i.test(label))throw Error('Actor o etiqueta inválida');
 const access=JSON.parse(await fs.readFile(path.join(here,'qa-access.local.json'),'utf8'));
 const context=await chromium.launchPersistentContext(path.join(here,'chrome-'+label),{channel:'chrome',headless:true,viewport:{width:1440,height:1100},locale:'es-VE'});
 const page=await context.newPage();
 const report={at:new Date().toISOString(),actor,label,origin:'http://localhost:3007',network:[],console:[],errors:[],checks:[]};
 page.on('pageerror',error=>report.errors.push(error.message));
 page.on('console',message=>{if(['error','warning'].includes(message.type()))report.console.push(message.text());});
 const pending=[];
 page.on('response',response=>{
  if(!response.url().includes('/api/'))return;
  const entry={url:response.url(),method:response.request().method(),status:response.status()};
  report.network.push(entry);
  if(entry.method==='POST'&&!entry.url.includes('/auth/')){
   entry.request=response.request().postDataJSON();
   pending.push(response.json().then(body=>entry.body=body).catch(()=>{}));
  }
 });
 async function snapshot(name){await page.screenshot({path:path.join(here,label+'-'+name+'.png'),fullPage:true});await fs.writeFile(path.join(here,label+'-'+name+'.txt'),await page.locator('body').innerText());}
 async function finish(error){
  if(error)report.failure=error.stack??String(error);
  await Promise.allSettled(pending);
  await snapshot(error?'failure':'final').catch(()=>{});
  await fs.writeFile(path.join(here,label+'-report.json'),JSON.stringify(report,null,2));
  await context.close();
 }
 try{
  await page.goto(report.origin+route);
  await Promise.race([
   page.locator('input[type=password]').waitFor({timeout:25000}),
   page.getByRole('heading',{name:route==='/proformas'?'Proformas':'Liquidaciones',exact:true}).waitFor({timeout:25000}),
  ]);
  if(await page.locator('input[type=password]').count()){
   await page.getByRole('textbox').first().fill(access[actor]);
   await page.locator('input[type=password]').fill(access.password);
   const response=page.waitForResponse(r=>r.url().endsWith('/api/auth/login')&&r.request().method()==='POST');
   await page.getByRole('button',{name:/iniciar sesi[oó]n|ingresar/i}).click();
   report.loginStatus=(await response).status();
   if(report.loginStatus!==200)throw Error('Login HTTP '+report.loginStatus);
   await page.locator('input[type=password]').waitFor({state:'hidden',timeout:25000});
   await page.goto(report.origin+route);
  }
 }catch(error){await finish(error);throw error;}
 return {page,context,report,snapshot,finish};
}
