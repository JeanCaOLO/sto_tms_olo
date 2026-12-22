// @vitest-environment jsdom
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import CarrierModal from './CarrierModal';

const state=vi.hoisted(()=>({updates:[] as Record<string,unknown>[]}));
vi.mock('../../../lib/api-client',()=>({apiClient:{auth:{getUser:async()=>({data:{user:{id:'auth-a'}}})},from:(table:string)=>{
 const query:any={select:()=>query,eq:()=>query,
 order:async()=>({data:[{id:'cr',name:'Costa Rica'}]}),
 single:async()=>({data:{organization_id:'org-a'}}),
 update:(values:Record<string,unknown>)=>{state.updates.push(values);return query;},
 then:(resolve:any)=>Promise.resolve({error:null,data:table==='app_users'?{organization_id:'org-a'}:[]}).then(resolve),
 };return query;
}}}));
vi.mock('../carrier-contract',()=>({uploadCarrierContract:vi.fn(),openCarrierContract:vi.fn(),removeCarrierContract:vi.fn(),validateContractFile:vi.fn()}));
const carrier={id:'carrier-a',code:'CAR-QA',name:'Transportista QA',tax_id:'TEST',contact_name:'Contacto QA',email:'qa@example.test',phone:'00000000',address:'QA',country_id:'cr',status:'active',payment_account:'TEST-ACCOUNT',softland_code:'SOFT-QA',is_flota_propia:false};
afterEach(cleanup);
beforeEach(()=>{state.updates.length=0;});

it.each([
 {own:false,rate:'',warn:true},
 {own:true,rate:'',warn:false},
 {own:false,rate:'FIXED',warn:false},
])('avisa según tipo de flota y configuración: $own / $rate',async({own,rate,warn})=>{
 render(<CarrierModal isOpen onClose={()=>{}} onSave={()=>{}} carrier={{...carrier,is_flota_propia:own,rate_type:rate as 'FIXED'|''}}/>);
 await waitFor(()=>expect((screen.getByLabelText('Forma de pago / liquidación') as HTMLSelectElement).value).toBe(rate));
 expect(screen.queryByText('Sin forma de cobro')!==null).toBe(warn);
});

it('permite guardar incompleto sin inventar montos ni cambiar datos comerciales',async()=>{
 const saved=vi.fn();
 const view=render(<CarrierModal isOpen onClose={()=>{}} onSave={saved} carrier={{...carrier,rate_type:''}}/>);
 await screen.findByRole('option',{name:'Costa Rica'});
 fireEvent.submit(view.container.querySelector('form')!);
 await waitFor(()=>expect(saved).toHaveBeenCalledOnce());
 expect(state.updates).toHaveLength(1);
 expect(state.updates[0]).toMatchObject({rate_type:null,flat_rate_amount:null,payment_account:'TEST-ACCOUNT',softland_code:'SOFT-QA',name:'Transportista QA'});
});

it('conserva las modalidades disponibles sin introducir una tarifa por defecto',async()=>{
 render(<CarrierModal isOpen onClose={()=>{}} onSave={()=>{}} carrier={{...carrier,rate_type:''}}/>);
 const select=screen.getByLabelText('Forma de pago / liquidación') as HTMLSelectElement;
 expect(Array.from(select.options).map(o=>o.value)).toEqual(['','PER_KM','PER_UNIT','FIXED','VOLUME','TENDERING']);
 expect(select.value).toBe('');
});
