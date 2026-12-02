"""Perfiles y recorridos nuevos SOLO en qa_cierre; no altera identidades anteriores."""
import json
from datetime import timedelta
from uuid import NAMESPACE_URL,uuid5
import bcrypt
from qa_env import HERE,PRIVATE_ACCESS,connect

pg=connect()
out=HERE/'closure-fixture.json'
assert not out.exists(),'Conservar fixture; no repetir'
base=json.loads((HERE/'fixture.json').read_text('utf8'))['ids']
cases=json.loads((HERE/'tarifas-fixture.json').read_text('utf8'))['cases']
crc=next(row for row in cases if row['currency']=='CRC' and row['lane']=='UI')
usd=next(row for row in cases if row['currency']=='USD' and row['lane']=='UI')
uid=lambda label:str(uuid5(NAMESPACE_URL,'QA-CIERRE-20261202:'+label))
access=json.loads(PRIVATE_ACCESS.read_text('utf8'))
role,user,auth=uid('liquidador-role'),uid('liquidador-user'),uid('liquidador-auth')
email='qa-cierre-liquidador@example.invalid'
report={'base':'3aa86378f7ec17d3923603f14bf5b7220c318859','namespace':'QA-CIERRE-20261202',
        'role':role,'user':user,'email':email,'country':crc['country'],'foreign_country':usd['country'],
        'proformas':{},'alerts':[],'reparto':{}}
with pg.transaction() as run:
    old_users=run('SELECT id,auth_user_id,role_id,organization_id FROM tbl_app_users ORDER BY id')
    old_roles=run('SELECT id,name,all_countries FROM tbl_roles ORDER BY id')
    assert not run("SELECT id FROM tbl_roles WHERE name='Liquidador'")
    for key,path,sort in [('dashboard','/dashboard',10),('tarifas','/liquidaciones',60),
                          ('tarifas.proformas','/proformas',72),('conductores','/conductores',100),
                          ('transportistas','/transportistas',90)]:
        run('INSERT INTO tbl_app_modules(key,path,sort_order) VALUES (%s,%s,%s)',[key,path,sort])
    run('INSERT INTO tbl_roles(id,name,description,all_countries) VALUES (%s,%s,%s,false)',
        [role,'Liquidador','QA-CIERRE: lectura, sin edición general, país único'])
    for key in ['tarifas.proformas','conductores']:
        run("INSERT INTO tbl_role_permissions(role_id,module_key,action) VALUES (%s,%s,'view')",[role,key])
    run('INSERT INTO tbl_role_countries(role_id,country_id) VALUES (%s,%s)',[role,crc['country']])
    run('INSERT INTO tbl_app_users(id,auth_user_id,email,full_name,role_id,organization_id) VALUES (%s,%s,%s,%s,%s,%s)',
        [user,auth,email,'QA Liquidador cierre',role,base['organization']])
    run('INSERT INTO tbl_user_scopes(id,app_user_id,country_id) VALUES (%s,%s,%s)',[uid('liquidador-scope'),user,crc['country']])
    run('INSERT INTO tbl_auth_credentials(auth_user_id,email,password_hash) VALUES (%s,%s,%s)',
        [auth,email,bcrypt.hashpw(access['password'].encode(),bcrypt.gensalt()).decode()])
    for label,mode in [('approve','role'),('reject','user'),('not-turn','role'),('not-assigned','role'),('foreign','role')]:
        key='QA-CIERRE-003-'+label.upper()
        country=usd['country'] if label=='foreign' else crc['country']
        carrier=usd['carrier'] if label=='foreign' else crc['carrier']
        run("INSERT INTO tbl_tarifas_proformas(id,country_id,number,carrier_id,carrier_name,status,currency,total_amount,created_by,created_at,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,'En Revisión',%s,0,%s,now(),now())",
            [key,country,key,carrier,'QA casa de Proformas','USD' if label=='foreign' else 'CRC',access['admin']])
        run("INSERT INTO tbl_tarifas_proforma_phases(id,proforma_id,position,name,approver_type,role_name,approver_label,state) VALUES (%s,%s,1,'Fase previa QA','role','Administrador','Administrador',%s)",
            [key+'-first',key,'pendiente' if label=='not-turn' else 'aprobada'])
        run("INSERT INTO tbl_tarifas_proforma_phases(id,proforma_id,position,name,approver_type,role_name,user_id,approver_label,state) VALUES (%s,%s,2,'Decisión QA',%s,%s,%s,%s,'pendiente')",
            [key+'-second',key,mode,'QA Otro rol' if label=='not-assigned' else 'Liquidador' if mode=='role' else None,
             user if mode=='user' else None,'Liquidador QA' if mode=='role' else email])
        report['proformas'][label]={'id':key,'phase':key+'-second','country':country}
    today=run("SELECT (now() AT TIME ZONE 'America/Costa_Rica')::date AS today")[0]['today']
    for label,country in [('allowed',crc['country']),('foreign',usd['country'])]:
        carrier,driver=uid('alerts-carrier-'+label),uid('alerts-driver-'+label)
        run('INSERT INTO tbl_carriers(id,organization_id,name,code,country_id,contract_expiry) VALUES (%s,%s,%s,%s,%s,%s)',
            [carrier,base['organization'],'QA CIERRE contrato '+label,'QA-CIERRE-'+label,country,today+timedelta(days=5)])
        run('INSERT INTO tbl_drivers(id,organization_id,carrier_id,code,full_name,license_number,license_expiry,phone) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
            [driver,base['organization'],carrier,'QA-CIERRE-'+label,'QA CIERRE licencia '+label,'QA-CIERRE-'+label,today-timedelta(days=2),'00000000'])
        report['alerts'] += [{'id':carrier,'type':'carrier_contract','country':country},{'id':driver,'type':'driver_license','country':country}]
    # Casos de mensajes separados: no alteran ninguno de los carriles de emisión.
    bad_carrier=uid('missing-carrier')
    run("INSERT INTO tbl_carriers(id,organization_id,name,code,country_id,rate_type) VALUES (%s,%s,'QA CIERRE tarifa incompleta','QA-CIERRE-MISSING',%s,'FIXED')",
        [bad_carrier,base['organization'],usd['country']])
    run("INSERT INTO tbl_tarifas_settlement_parties(id,carrier_id,status) VALUES (%s,%s,'active')",[uid('missing-party'),bad_carrier])
    for label,carrier,with_order in [('missing',bad_carrier,True),('empty',usd['carrier'],False)]:
        route=uid('reparto-'+label)
        run("INSERT INTO tbl_routes(id,organization_id,store_id,carrier_id,driver_id,vehicle_id,route_number,route_date,route_type_id,total_distance,total_stops,completed_stops,total_weight,total_volume,status) "
            "SELECT %s,organization_id,store_id,%s,driver_id,vehicle_id,%s,route_date,route_type_id,total_distance,%s,%s,total_weight,total_volume,status FROM tbl_routes WHERE id=%s",
            [route,carrier,'QA-CIERRE-REPARTO-'+label.upper(),1 if with_order else 0,1 if with_order else 0,usd['route']])
        if with_order:
            run('INSERT INTO tbl_dispatch_guides(id,organization_id,route_id,order_id,guide_number,sequence_number,status,delivery_status) '
                "SELECT %s,organization_id,%s,order_id,'QA-CIERRE-REPARTO-MISSING',1,status,delivery_status FROM tbl_dispatch_guides WHERE id=%s",
                [uid('missing-guide'),route,usd['guide']])
        report['reparto'][label]=route
    assert run('SELECT id,auth_user_id,role_id,organization_id FROM tbl_app_users WHERE id<>%s ORDER BY id',[user])==old_users
    assert run('SELECT id,name,all_countries FROM tbl_roles WHERE id<>%s ORDER BY id',[role])==old_roles
access['liquidador']=email
PRIVATE_ACCESS.write_text(json.dumps(access),encoding='utf8')
report['old_identities_unchanged']=True
out.write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report))
