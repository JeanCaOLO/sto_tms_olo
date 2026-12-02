import fs from 'node:fs/promises';
import path from 'node:path';
import {open,root} from './browser-retest.mjs';
const out=path.join(root,'TMS AHORA SI/QA_CAMBIOS/RETEST_REPARTO_2026-12-02');
const f=JSON.parse(await fs.readFile(path.join(out,'fixture.json'),'utf8'));
const x=await open('admin','reparto-cotejo-final','/liquidaciones');let failure;
try{
 await x.context.route('**/api/**',route=>{
  const r=route.request(),p=new URL(r.url()).pathname;
  return ['GET','HEAD','OPTIONS'].includes(r.method())||['/api/tarifas/batch','/api/v1/audit/events'].includes(p)?route.continue():route.abort('blockedbyclient');
 });
 await x.page.locator('select').first().selectOption({label:'QA R02 USD'});
 const row=x.page.getByRole('row').filter({hasText:f.cases.valid.number});await row.waitFor();
 const listText=await row.innerText();
 await row.getByRole('button',{name:/Liquidar$/}).click();
 const d=x.page.getByRole('dialog');await d.getByText('QA casa USD',{exact:false}).waitFor();
 await d.getByRole('button',{name:/Ver más: pedidos/}).click();
 const orderRow=d.getByRole('row').filter({hasText:f.marker+'-valid'});
 await orderRow.waitFor();
 const count=await orderRow.count();if(count!==1)throw Error('Cantidad de filas inesperada');
 const allocation=d.getByRole('row').filter({hasText:'100.00 %'});await allocation.waitFor();
 const text=await d.innerText();if(!text.includes('Sin devoluciones en este viaje.'))throw Error('Devoluciones no acreditadas');
 const r={at:new Date().toISOString(),listText,orderRow:await orderRow.innerText(),orderRows:count,allocationRow:await allocation.innerText(),noReturns:true,emitClicked:false};
 await fs.writeFile(path.join(out,'crosscheck.json'),JSON.stringify(r,null,2));
 await x.page.screenshot({path:path.join(out,'09-cotejo-pedidos-reparto.png'),fullPage:true});
 await fs.writeFile(path.join(out,'09-cotejo-pedidos-reparto.txt'),await x.page.locator('body').innerText());
 console.log(JSON.stringify(r));
}catch(e){failure=e;}finally{await x.finish(failure);}
if(failure)throw failure;
