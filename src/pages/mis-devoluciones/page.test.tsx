// @vitest-environment jsdom
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import MisDevolucionesPage from './page';
import * as api from './api/solicitudesApi';

const state=vi.hoisted(()=>({user:{id:'client-a'},canCreate:true}));
vi.mock('../../hooks/useAuth',()=>({useAuth:()=>({user:state.user,loading:false})}));
vi.mock('../../hooks/usePermissions',()=>({usePermissions:()=>({loading:false,
 can:(module:string,action:string)=>module==='devoluciones_solicitud'&&(action==='view'||state.canCreate)})}));
vi.mock('./api/solicitudesApi',async(importOriginal)=>({
 ...await importOriginal<typeof import('./api/solicitudesApi')>(),
 getClientAssignment:vi.fn(),createRequest:vi.fn(),uploadFile:vi.fn(),listMyRequests:vi.fn(),getRequest:vi.fn(),getFileUrl:vi.fn(),
 getReturnCustomers:vi.fn(),getReturnOrders:vi.fn(),getReturnOrderDetail:vi.fn(),
}));
const created={id:'req-a',request_number:'SOL-2026-11-0001',status:'pendiente_asignacion'};
const summary={...created,created_at:'2026-11-12T13:00:00Z',items:1};
const detail={request:{...summary,customer_id:'company-a',customer_name:'Empresa A',requested_by:'client-a',
 decided_by:'operator-a',decided_by_name:'Operador de prueba',decided_at:'2026-11-12T13:10:00Z',status:'rechazada',rejection_reason:'Falta evidencia del empaque'},
 items:[{id:'item-a',line_number:1,product_code:'COD-1',product_name:'Producto',quantity:2,reason_code:'danado',description:'Roto',
 files:[{id:'file-photo',kind:'photo',mime_type:'image/jpeg',size_bytes:12},{id:'file-video',kind:'video',mime_type:'video/mp4',size_bytes:20}]}]};
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(r=>{resolve=r;});return {promise,resolve};}
const customer={id:'customer-a',name:'Destinatario'};
const order={order_id:'order-a',order_number:'PED-1',order_date:'2026-11-12'};
const point={order_id:'order-a',order_number:'PED-1',delivery_point_id:'point-a',point_name:'Punto A',address:'Calle A',
 final_customer_name:'Destinatario',zone_name:'Zona A',country_id:'country-a',warehouse_id:'warehouse-a'};
const balance=[{id:'order-item-a',line_number:1,product_code:'COD-1',product_name:'Producto',presentation:'CAJA',quantity:10,remaining:10}];
async function selectOption(label:RegExp, name:RegExp, value:string) {
 const select=await screen.findByLabelText(label);
 await within(select).findByRole('option',{name});
 fireEvent.change(select,{target:{value}});
}
async function chooseCustomer(name: RegExp) {
 const input=await screen.findByRole('combobox',{name:/Cliente final/});
 fireEvent.focus(input);
 fireEvent.click(await within(screen.getByRole('listbox')).findByRole('option',{name}));
}
async function chooseOrigin(){
 await chooseCustomer(/Destinatario/);
 await selectOption(/^Pedido \*/,/PED-1.*12\/11\/2026/,'order-a');
 await screen.findByText(/Punto A · Calle A/);
 const pointSelect=screen.queryByRole('combobox',{name:/Punto de recolecta/});
 if(pointSelect)fireEvent.change(pointSelect,{target:{value:'point-a'}});
 await selectOption(/Línea del pedido/,/COD-1/,'order-item-a');
}
async function ready(){render(<MisDevolucionesPage/>);await screen.findByText('Empresa A');await chooseOrigin();}
function fill(){
 fireEvent.change(screen.getByLabelText(/Línea del pedido/),{target:{value:'order-item-a'}});
 fireEvent.change(screen.getByLabelText(/Código del artículo/),{target:{value:'COD-1'}});
 fireEvent.change(screen.getByLabelText(/Nombre del artículo/),{target:{value:'Producto'}});
 fireEvent.change(screen.getByLabelText(/Cantidad a devolver/),{target:{value:'2'}});
 fireEvent.change(screen.getByLabelText(/Motivo \*/),{target:{value:'danado'}});
}
function submit(){fireEvent.submit(screen.getByRole('button',{name:/Enviar solicitud|Enviando/}).closest('form')!);}
async function openDetail(){
 fireEvent.click(screen.getByRole('tab',{name:'Mis solicitudes'}));
 fireEvent.click(await screen.findByRole('button',{name:`Ver detalle ${created.request_number}`}));
 await screen.findByText('Falta evidencia del empaque');
}
beforeEach(()=>{
 vi.resetAllMocks();state.user={id:'client-a'};state.canCreate=true;
 vi.mocked(api.getClientAssignment).mockResolvedValue({id:'company-a',name:'Empresa A'});
 vi.mocked(api.getReturnCustomers).mockResolvedValue({items:[customer],next_cursor:null});
 vi.mocked(api.getReturnOrders).mockResolvedValue({items:[order],next_cursor:null});
 vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[point],balance});
 vi.mocked(api.listMyRequests).mockResolvedValue([summary]);
 vi.mocked(api.createRequest).mockResolvedValue(created);
 vi.mocked(api.getRequest).mockResolvedValue(detail as Awaited<ReturnType<typeof api.getRequest>>);
 vi.mocked(api.uploadFile).mockResolvedValue({key:'uploaded-key'});
 vi.mocked(api.getFileUrl).mockResolvedValue({url:'https://evidence.invalid/file',kind:'photo',mime_type:'image/jpeg',expires_in:300});
});
afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks();});

describe('Cliente T05',()=>{
 it.each(['cr','ve'])('distingue carga y pedidos vacíos para %s',async(country)=>{
  const pending=deferred<api.ReturnDiscoveryPage<api.ReturnOrder>>();
  vi.mocked(api.getReturnOrders).mockReturnValue(pending.promise);
  render(<MisDevolucionesPage company={{id:`company-${country}`,name:`Empresa ${country}`}}/>);
  await chooseCustomer(/Destinatario/);
  await screen.findByText('Cargando pedidos…');
  expect((screen.getByLabelText(/^Pedido \*/) as HTMLSelectElement).disabled).toBe(true);
  expect(screen.queryByText('No hay pedidos para esta búsqueda.')).toBeNull();
  await act(async()=>pending.resolve({items:[],next_cursor:null}));
  await screen.findByText('No hay pedidos para esta búsqueda.');
  expect(api.getReturnOrders).toHaveBeenCalledWith(`company-${country}`,'customer-a','',undefined,expect.any(AbortSignal));
 });
 it('reintenta pedidos fallidos sin enviar una solicitud',async()=>{
  vi.mocked(api.getReturnOrders).mockRejectedValueOnce(new Error('Consulta de pedidos fallida'));
  render(<MisDevolucionesPage/>);
  await chooseCustomer(/Destinatario/);
  await screen.findByText('Consulta de pedidos fallida');
  expect((screen.getByLabelText(/^Pedido \*/) as HTMLSelectElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:'Reintentar pedidos'}));
  await screen.findByRole('option',{name:/PED-1/});
  expect(api.getReturnOrders).toHaveBeenCalledTimes(2);
  expect(api.createRequest).not.toHaveBeenCalled();
 });
 it('reintenta la consulta de artículos fallida',async()=>{
  vi.mocked(api.getReturnOrderDetail).mockRejectedValueOnce(new Error('Consulta de artículos fallida'));
  render(<MisDevolucionesPage/>);
  await chooseCustomer(/Destinatario/);
  await selectOption(/^Pedido \*/,/PED-1/,'order-a');
  await screen.findByText('Consulta de artículos fallida');
  expect(screen.queryByText('Este pedido no tiene artículos con saldo disponible.')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Reintentar artículos'}));
  await selectOption(/Línea del pedido/,/COD-1/,'order-item-a');
  expect(api.getReturnOrderDetail).toHaveBeenCalledTimes(2);
  expect(api.createRequest).not.toHaveBeenCalled();
 });
 it('reintentar pedidos conserva archivos y cantidades del borrador',async()=>{
  await ready();fill();
  fireEvent.change(screen.getByLabelText('Archivos del artículo 1'),{target:{files:[new File(['x'],'foto.jpg',{type:'image/jpeg'})]}});
  vi.mocked(api.getReturnOrders).mockRejectedValueOnce(new Error('Búsqueda fallida'));
  fireEvent.change(screen.getByLabelText('Filtrar pedidos por código de artículo'),{target:{value:'OTRO'}});
  await screen.findByText('Búsqueda fallida');
  fireEvent.click(screen.getByRole('button',{name:'Reintentar pedidos'}));
  await waitFor(()=>expect(screen.queryByText('Búsqueda fallida')).toBeNull());
  expect((screen.getByLabelText(/Cantidad a devolver/) as HTMLInputElement).value).toBe('2');
  expect(screen.getByText('foto.jpg')).toBeTruthy();
  expect(api.createRequest).not.toHaveBeenCalled();
 });
 it.each(['cr','ve'])('informa un pedido sin artículos disponibles para %s',async(country)=>{
  vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[{...point,country_id:country}],balance:[]});
  render(<MisDevolucionesPage company={{id:`company-${country}`,name:country}}/>);
  await chooseCustomer(/Destinatario/);
  await selectOption(/^Pedido \*/,/PED-1/,'order-a');
  await screen.findByText('Este pedido no tiene artículos con saldo disponible.');
  expect(screen.queryByLabelText(/Línea del pedido/)).toBeNull();
  expect((screen.getByRole('button',{name:'Enviar solicitud'}) as HTMLButtonElement).disabled).toBe(true);
 });
 it('no ofrece líneas agotadas cuando hay otras con saldo',async()=>{
  vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[point],balance:[
   {...balance[0],id:'exhausted',product_code:'AGOTADO',remaining:0},...balance,
  ]});
  await ready();
  const select=screen.getByLabelText(/Línea del pedido/) as HTMLSelectElement;
  expect(select.disabled).toBe(false);
  expect(within(select).queryByRole('option',{name:/AGOTADO/})).toBeNull();
  expect(select.value).toBe('order-item-a');
 });
 it('ignora artículos tardíos al cambiar de pedido',async()=>{
  const old=deferred<Awaited<ReturnType<typeof api.getReturnOrderDetail>>>();
  vi.mocked(api.getReturnOrders).mockResolvedValue({items:[order,{...order,order_id:'order-b',order_number:'PED-2'}],next_cursor:null});
  vi.mocked(api.getReturnOrderDetail).mockReturnValueOnce(old.promise).mockResolvedValue({points:[point],balance:[]});
  render(<MisDevolucionesPage/>);
  await chooseCustomer(/Destinatario/);
  await selectOption(/^Pedido \*/,/PED-1/,'order-a');
  await screen.findByText('Cargando artículos…');
  const signal=vi.mocked(api.getReturnOrderDetail).mock.calls[0][3];
  await selectOption(/^Pedido \*/,/PED-2/,'order-b');
  await screen.findByText('Este pedido no tiene artículos con saldo disponible.');
  expect(signal.aborted).toBe(true);
  await act(async()=>old.resolve({points:[point],balance}));
  expect(screen.queryByLabelText(/Línea del pedido/)).toBeNull();
 });
 it.each(['cr','ve'])('muestra artículos elegibles de la empresa de %s',async(country)=>{
  vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[{...point,country_id:country}],
   balance:balance.map(row=>({...row,product_code:`ART-${country}`}))});
  render(<MisDevolucionesPage company={{id:`company-${country}`,name:country}}/>);
  await chooseCustomer(/Destinatario/);
  await selectOption(/^Pedido \*/,/PED-1/,'order-a');
  await selectOption(/Línea del pedido/,new RegExp(`ART-${country}`),'order-item-a');
  expect((screen.getByLabelText(/Código del artículo/) as HTMLInputElement).value).toBe(`ART-${country}`);
  expect(api.getReturnOrderDetail).toHaveBeenCalledWith(`company-${country}`,'customer-a','order-a',expect.any(AbortSignal));
 });
 it('ignora pedidos tardíos al cambiar de empresa',async()=>{
  const old=deferred<api.ReturnDiscoveryPage<api.ReturnOrder>>();
  vi.mocked(api.getReturnOrders).mockReturnValueOnce(old.promise);
  const page=render(<MisDevolucionesPage key="ve" company={{id:'company-ve',name:'Empresa VE'}}/>);
  await chooseCustomer(/Destinatario/);
  await screen.findByText('Cargando pedidos…');
  const signal=vi.mocked(api.getReturnOrders).mock.calls[0][4];
  page.rerender(<MisDevolucionesPage key="cr" company={{id:'company-cr',name:'Empresa CR'}}/>);
  await waitFor(()=>expect((screen.getByRole('combobox',{name:/Cliente final/}) as HTMLInputElement).disabled).toBe(false));
  expect(signal.aborted).toBe(true);
  await act(async()=>old.resolve({items:[order],next_cursor:null}));
  expect(screen.queryByRole('option',{name:/PED-1/})).toBeNull();
  expect(api.getReturnOrderDetail).not.toHaveBeenCalled();
 });
 it('busca por cliente, filtra pedidos por código y carga el saldo de un solo pedido',async()=>{
  const oldOrder={order_id:'old',order_number:'PED-ANTIGUO',order_date:'2025-01-30'};
  vi.mocked(api.getReturnOrders).mockResolvedValueOnce({items:[order],next_cursor:'page-2'})
   .mockResolvedValueOnce({items:[{...order,order_id:'second',order_number:'PED-2'}],next_cursor:null})
   .mockResolvedValueOnce({items:[oldOrder],next_cursor:null});
  vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[point],balance:[]});
  render(<MisDevolucionesPage/>);
  await screen.findByText('Empresa A');
  expect(api.getReturnOrders).not.toHaveBeenCalled();
  expect(api.getReturnOrderDetail).not.toHaveBeenCalled();
  const clientInput=screen.getByRole('combobox',{name:/Cliente final/});
  fireEvent.focus(clientInput);
  fireEvent.change(clientInput,{target:{value:' De '}});
  fireEvent.change(clientInput,{target:{value:' Desti '}});
  await waitFor(()=>expect(api.getReturnCustomers).toHaveBeenLastCalledWith(undefined,'Desti',undefined,expect.any(AbortSignal)));
  expect(api.getReturnCustomers).not.toHaveBeenCalledWith(undefined,'De',undefined,expect.any(AbortSignal));
  await within(screen.getByRole('listbox')).findByRole('option',{name:'Destinatario'});
  fireEvent.keyDown(clientInput,{key:'ArrowDown'});
  expect(clientInput.getAttribute('aria-activedescendant')).toBeTruthy();
  fireEvent.keyDown(clientInput,{key:'Enter'});
  expect((clientInput as HTMLInputElement).value).toBe('Destinatario');
  expect(screen.queryByRole('listbox')).toBeNull();
  fireEvent.click(await screen.findByRole('button',{name:'Cargar más pedidos'}));
  await screen.findByRole('option',{name:/PED-2/});
  expect(screen.getAllByRole('option',{name:/PED-1/})).toHaveLength(1);
  expect(api.getReturnOrders).toHaveBeenLastCalledWith(undefined,'customer-a','','page-2',expect.any(AbortSignal));
  fireEvent.change(screen.getByLabelText('Filtrar pedidos por código de artículo'),{target:{value:' SKU-OLD '}});
  await selectOption(/^Pedido \*/,/PED-ANTIGUO.*30\/01\/2025/,'old');
  expect(screen.queryByRole('option',{name:/PED-2/})).toBeNull();
  expect(api.getReturnOrders).toHaveBeenLastCalledWith(undefined,'customer-a','SKU-OLD',undefined,expect.any(AbortSignal));
  expect(api.getReturnOrderDetail).toHaveBeenCalledExactlyOnceWith(undefined,'customer-a','old',expect.any(AbortSignal));
  expect(await screen.findByText('Este pedido no tiene artículos con saldo disponible.')).toBeTruthy();
  expect(screen.queryByRole('combobox',{name:/Punto de recolecta/})).toBeNull();
  expect((screen.getByRole('button',{name:'Enviar solicitud'}) as HTMLButtonElement).disabled).toBe(true);
 });
 it('cancela pedidos del cliente anterior e ignora su respuesta tardía',async()=>{
  const stale=deferred<api.ReturnDiscoveryPage<api.ReturnOrder>>();
  vi.mocked(api.getReturnCustomers).mockResolvedValue({items:[customer,{id:'customer-b',name:'Otro cliente'}],next_cursor:null});
  vi.mocked(api.getReturnOrders).mockReturnValueOnce(stale.promise)
   .mockResolvedValueOnce({items:[{...order,order_number:'PED-OTRO'}],next_cursor:null});
  render(<MisDevolucionesPage/>);
  await chooseCustomer(/Destinatario/);
  const request=vi.mocked(api.getReturnOrders).mock.calls[0][4];
  await chooseCustomer(/Otro cliente/);
  await screen.findByRole('option',{name:/PED-OTRO/});
  expect(request.aborted).toBe(true);
  await act(async()=>{stale.resolve({items:[order],next_cursor:null});});
  expect(screen.queryByRole('option',{name:/PED-1/})).toBeNull();
 });
 it('filtrar por código conserva el pedido y el borrador hasta elegir otro',async()=>{
  const alternate={...order,order_id:'alternate',order_number:'PED-2'};
  vi.mocked(api.getReturnOrders).mockResolvedValueOnce({items:[order],next_cursor:null})
   .mockResolvedValue({items:[alternate],next_cursor:null});
  await ready();fill();
  fireEvent.change(screen.getByLabelText('Filtrar pedidos por código de artículo'),{target:{value:'OTRO'}});
  await screen.findByRole('option',{name:/PED-2/});
  const select=screen.getByRole('combobox',{name:/^Pedido \*/});
  expect((select as HTMLSelectElement).value).toBe('order-a');
  expect((screen.getByLabelText(/Cantidad a devolver/) as HTMLInputElement).value).toBe('2');
  const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
  fireEvent.change(select,{target:{value:'alternate'}});
  expect(confirm).toHaveBeenCalledOnce();
  expect((select as HTMLSelectElement).value).toBe('order-a');
 });
 it('cambiar el punto tras fallar una subida conserva el nuevo origen al reintentar',async()=>{
  vi.mocked(api.getReturnOrderDetail).mockResolvedValue({points:[point,{...point,delivery_point_id:'point-b',point_name:'Punto B'}],balance});
  const confirm=vi.spyOn(window,'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.mocked(api.uploadFile).mockRejectedValueOnce(new Error('Fallo de foto')).mockResolvedValue({key:'photo-key'});
  await ready();fill();fireEvent.change(screen.getByLabelText('Archivos del artículo 1'),{
   target:{files:[new File(['x'],'foto.jpg',{type:'image/jpeg'})]}});
  submit();await screen.findByText('Fallo de foto');
  const pointSelect=screen.getByLabelText(/Punto de recolecta/) as HTMLSelectElement;
  fireEvent.change(pointSelect,{target:{value:'point-b'}});
  expect(pointSelect.value).toBe('point-a');
  expect(screen.getByText('foto.jpg')).toBeTruthy();
  fireEvent.change(pointSelect,{target:{value:'point-b'}});
  expect(confirm).toHaveBeenCalledTimes(2);
  await within(screen.getByLabelText(/Línea del pedido/)).findByRole('option',{name:/COD-1/});fill();submit();
  await screen.findByText(/Recibimos su solicitud/);
  expect(api.createRequest).toHaveBeenCalledWith(expect.any(Array),expect.any(String),undefined,'order-a','point-b');
 });
 it('reintenta un envío incierto aunque el punto ya no aparezca en el catálogo',async()=>{
  const journal=new Map();
  vi.mocked(api.createRequest).mockRejectedValueOnce(new Error('Respuesta perdida')).mockResolvedValue(created);
  const page=render(<MisDevolucionesPage journal={journal}/>);
  await screen.findByText('Empresa A');await chooseOrigin();fill();submit();await screen.findByText('Respuesta perdida');
  const original=vi.mocked(api.createRequest).mock.calls[0];page.unmount();
  vi.mocked(api.getReturnOrderDetail).mockRejectedValue(new Error('Ya no está disponible'));
  render(<MisDevolucionesPage journal={journal}/>);await screen.findByText('Empresa A');
  await waitFor(()=>expect((screen.getByLabelText(/Nombre del artículo/) as HTMLInputElement).value).toBe('Producto'));
  submit();await screen.findByText(/Recibimos su solicitud/);
  expect(vi.mocked(api.createRequest).mock.calls[1]).toEqual(original);
 });
 it('muestra empresa asignada fija y etiqueta recolecta',async()=>{
  await ready();expect(screen.getByText('Recolecta')).toBeTruthy();
  expect(screen.queryByRole('combobox',{name:/Empresa/})).toBeNull();
  expect(screen.getByText(/servidor comprueba el saldo acumulado/i)).toBeTruthy();
 });
 it('exige nombre antes de subir archivos o crear',async()=>{
  await ready();fill();fireEvent.change(screen.getByLabelText(/Nombre del artículo/),{target:{value:' '}});submit();
  expect(await screen.findByText('Escribe el nombre del artículo.')).toBeTruthy();
  expect(api.createRequest).not.toHaveBeenCalled();expect(api.uploadFile).not.toHaveBeenCalled();
 });
 it('bloquea envio sin asignacion valida y permite reintentar su consulta',async()=>{
  vi.mocked(api.getClientAssignment).mockRejectedValueOnce(new Error('No tienes empresa asignada.'));
  render(<MisDevolucionesPage/>);await screen.findByText('No tienes empresa asignada.');submit();
  expect(api.createRequest).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Reintentar empresa'}));await screen.findByText('Empresa A');
 });
 it('impide doble envio aun con dos eventos submit antes de terminar',async()=>{
  const pending=deferred<typeof created>();vi.mocked(api.createRequest).mockReturnValue(pending.promise);
  await ready();fill();act(()=>{submit();submit();});
  await waitFor(()=>expect(api.createRequest).toHaveBeenCalledTimes(1));
  expect((screen.getByLabelText(/Código del artículo/) as HTMLInputElement).disabled).toBe(true);
  await act(async()=>{pending.resolve(created);});await screen.findByText(/Recibimos su solicitud/);
 });
 it('permite corregir cantidad tras rechazo confirmado por saldo sin reintentar el contenido anterior',async()=>{
  vi.mocked(api.createRequest).mockRejectedValueOnce(new api.RequestApiError(409,'Saldo insuficiente','RETURN_BALANCE_EXCEEDED')).mockResolvedValue(created);
  await ready();fill();submit();await screen.findByText('Saldo insuficiente');
  const quantity=await screen.findByLabelText(/Cantidad a devolver/) as HTMLInputElement;
  await waitFor(()=>expect(quantity.disabled).toBe(false));
  fireEvent.change(screen.getByLabelText(/Cantidad a devolver/),{target:{value:'1'}});
  submit();await screen.findByText(/Recibimos su solicitud/);
  const calls=vi.mocked(api.createRequest).mock.calls;
  expect(calls).toHaveLength(2);
  expect(calls[1][0][0].quantity).toBe(1);
  expect(calls[1][1]).not.toBe(calls[0][1]);
 });
 it.each([undefined,408,409,500])('conserva clave ante resultado incierto %s; nuevo envio cambia la clave',async(status)=>{
  vi.mocked(api.createRequest).mockRejectedValueOnce(status?new api.RequestApiError(status,'Tiempo agotado'):new Error('Tiempo agotado')).mockResolvedValue(created);
  await ready();fill();submit();await screen.findByText('Tiempo agotado');
  const first=vi.mocked(api.createRequest).mock.calls[0];
  expect(first[1]).toMatch(/^[0-9a-f-]{36}$/);
  expect((screen.getByLabelText(/Nombre del artículo/) as HTMLInputElement).disabled).toBe(true);
  submit();await screen.findByText(/Recibimos su solicitud/);
  expect(vi.mocked(api.createRequest).mock.calls[1]).toEqual(first);
  fireEvent.click(screen.getByRole('button',{name:'Nueva solicitud'}));
  await screen.findByLabelText(/Línea del pedido/);fill();submit();
  await waitFor(()=>expect(api.createRequest).toHaveBeenCalledTimes(3));
  expect(vi.mocked(api.createRequest).mock.calls[2][1]).not.toBe(first[1]);
 });
 it('no confirma si falla una subida y conserva los archivos subidos al reintentar',async()=>{
  vi.mocked(api.uploadFile).mockResolvedValueOnce({key:'photo-key'}).mockRejectedValueOnce(new Error('Fallo de video')).mockResolvedValueOnce({key:'video-key'});
  await ready();fill();fireEvent.change(screen.getByLabelText('Archivos del artículo 1'),{target:{files:[
   new File(['x'],'foto.jpg',{type:'image/jpeg'}),new File(['x'],'video.mp4',{type:'video/mp4'})]}});
  submit();await screen.findByText('Fallo de video');expect(api.createRequest).not.toHaveBeenCalled();
  expect(screen.queryByText(/Recibimos su solicitud/)).toBeNull();submit();await screen.findByText(/Recibimos su solicitud/);
  expect(api.uploadFile).toHaveBeenCalledTimes(3);
  expect(vi.mocked(api.createRequest).mock.calls[0][0][0].files).toEqual([{key:'photo-key'},{key:'video-key'}]);
 });
 it('un error 403 de captura no se presenta como solicitud enviada',async()=>{
  vi.mocked(api.createRequest).mockRejectedValue(new api.RequestApiError(403,'Destino no autorizado'));
  await ready();fill();submit();await screen.findByText('Destino no autorizado');
  expect(screen.queryByText(/Recibimos su solicitud/)).toBeNull();
 });
 it('muestra detalle historico, empresa y motivo de rechazo sin acciones de operador',async()=>{
  await ready();await openDetail();const modal=screen.getByRole('dialog');
  expect(within(modal).getByText('Empresa A')).toBeTruthy();expect(within(modal).getByText('COD-1')).toBeTruthy();
  expect(within(modal).getByText(/Operador de prueba/)).toBeTruthy();
  expect(within(modal).queryByRole('button',{name:/Aprobar|Rechazar/})).toBeNull();
 });
 it('firma fotos y videos por ID y renueva tras un error de imagen',async()=>{
  await ready();await openDetail();fireEvent.click(screen.getByRole('button',{name:'Ver foto 1'}));
  const image=await screen.findByAltText('Evidencia foto 1');expect(api.getFileUrl).toHaveBeenLastCalledWith('req-a','file-photo');
  fireEvent.error(image);fireEvent.click(screen.getByRole('button',{name:'Renovar foto 1'}));
  await waitFor(()=>expect(api.getFileUrl).toHaveBeenCalledTimes(2));
  fireEvent.click(screen.getByRole('button',{name:'Ver video 2'}));
  await waitFor(()=>expect(screen.getByLabelText('Evidencia video 2').tagName).toBe('VIDEO'));
  expect(api.getFileUrl).toHaveBeenLastCalledWith('req-a','file-video');
 });
 it('deniega detalle ajeno sin mostrar datos anteriores ni firmar archivos',async()=>{
  await ready();await openDetail();fireEvent.click(screen.getByRole('button',{name:'Cerrar detalle'}));
  vi.mocked(api.getRequest).mockRejectedValue(new Error('Solicitud no encontrada.'));
  fireEvent.click(screen.getByRole('button',{name:`Ver detalle ${created.request_number}`}));
  await screen.findByText('Solicitud no encontrada.');expect(screen.queryByText('Falta evidencia del empaque')).toBeNull();
  expect(api.getFileUrl).not.toHaveBeenCalled();
 });
 it('sin permiso create solo consulta y no muestra formulario de captura',async()=>{
  state.canCreate=false;render(<MisDevolucionesPage/>);await screen.findByText('Empresa A');expect(screen.queryByRole('button',{name:'Enviar solicitud'})).toBeNull();
  fireEvent.click(screen.getByRole('tab',{name:'Mis solicitudes'}));expect(await screen.findByText(created.request_number)).toBeTruthy();
 });
 it('al cambiar de usuario elimina borrador y resultados de la sesion anterior',async()=>{
  const page=render(<MisDevolucionesPage/>);await screen.findByText('Empresa A');await chooseOrigin();fill();
  state.user={id:'client-b'};vi.mocked(api.getClientAssignment).mockResolvedValue({id:'company-b',name:'Empresa B'});
  page.rerender(<MisDevolucionesPage/>);await screen.findByText('Empresa B');
  expect(screen.queryByLabelText(/Código del artículo/)).toBeNull();
  expect(screen.queryByText('Empresa A')).toBeNull();
 });
 it('no completa un envio pendiente si el usuario cambia durante la subida',async()=>{
  const upload=deferred<{key:string}>();vi.mocked(api.uploadFile).mockReturnValue(upload.promise);
  const page=render(<MisDevolucionesPage/>);await screen.findByText('Empresa A');await chooseOrigin();fill();
  fireEvent.change(screen.getByLabelText('Archivos del artículo 1'),{target:{files:[new File(['x'],'foto.jpg',{type:'image/jpeg'})]}});
  submit();await waitFor(()=>expect(api.uploadFile).toHaveBeenCalledTimes(1));
  state.user={id:'client-b'};vi.mocked(api.getClientAssignment).mockResolvedValue({id:'company-b',name:'Empresa B'});
  page.rerender(<MisDevolucionesPage/>);await screen.findByText('Empresa B');
  await act(async()=>{upload.resolve({key:'old-user-key'});});
  expect(api.createRequest).not.toHaveBeenCalled();
 });
 it('un enlace vencido se retira y puede renovarse sin usar la llave S3',async()=>{
  await ready();await openDetail();vi.useFakeTimers();
  vi.mocked(api.getFileUrl).mockResolvedValue({url:'https://evidence.invalid/photo',kind:'photo',mime_type:'image/jpeg',expires_in:1});
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Ver foto 1'}));});
  expect(screen.getByAltText('Evidencia foto 1')).toBeTruthy();
  await act(async()=>{vi.advanceTimersByTime(1000);});
  expect(screen.queryByAltText('Evidencia foto 1')).toBeNull();expect(screen.getByText(/El enlace venció/)).toBeTruthy();
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Renovar foto 1'}));});
  expect(api.getFileUrl).toHaveBeenCalledTimes(2);
 });
});
