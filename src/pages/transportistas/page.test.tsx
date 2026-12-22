// @vitest-environment jsdom
import {cleanup,render,screen,within} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import TransportistasPage from './page';

const records=vi.hoisted(()=>[
 {id:'third',name:'Tercero incompleto',is_flota_propia:false,rate_type:null,status:'active'},
 {id:'configured',name:'Tercero configurado',is_flota_propia:false,rate_type:'FIXED',status:'active'},
 {id:'own',name:'Flota propia',is_flota_propia:true,rate_type:null,status:'active'},
]);
vi.mock('../../lib/api-client',()=>({apiClient:{from:(table:string)=>({select:()=>({
 order:async()=>({data:table==='carriers'?records:[]}),eq:async()=>({count:0}),
})})}}));
vi.mock('../../hooks/useAuth',()=>({useAuth:()=>({appUser:{organization_id:'org'}})}));
vi.mock('../../hooks/use-module-permissions',()=>({useModulePermissions:()=>({canCreate:false,canEdit:false,canDelete:false})}));
vi.mock('./components/CarrierModal',()=>({default:()=>null}));
vi.mock('../../components/feature/CsvImportModal',()=>({default:()=>null}));
vi.mock('../../components/base/DataTable',()=>({default:({data,columns}:any)=><table><tbody>{data.map((row:any)=><tr key={row.id} data-testid={row.id}>{columns.map((c:any)=><td key={c.key}>{c.render?c.render(row):c.accessor?.(row)}</td>)}</tr>)}</tbody></table>}));
afterEach(cleanup);

it('identifica al tercero incompleto sin avisar a flota propia ni a un tercero configurado',async()=>{
 render(<TransportistasPage/>);
 const third=await screen.findByTestId('third');
 expect(within(third).queryByText('Sin forma de cobro')).not.toBeNull();
 expect(within(screen.getByTestId('configured')).queryByText('Sin forma de cobro')).toBeNull();
 expect(within(screen.getByTestId('own')).queryByText('Sin forma de cobro')).toBeNull();
 expect(within(screen.getByTestId('configured')).queryByText('Tarifa fija')).not.toBeNull();
});
