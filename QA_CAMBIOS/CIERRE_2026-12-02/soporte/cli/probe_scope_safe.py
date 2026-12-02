"""Login HTTP real del Liquidador QA; negativos no consumen decisiones válidas."""
import json
from pathlib import Path
import sys
from urllib.request import Request,urlopen
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'TMS AHORA SI/QA_CAMBIOS/cierre-20261202'
sys.path.insert(0,str(QA))
from qa_env import connect,PRIVATE_ACCESS
pg=connect()
from tms_common import permissions
fixture=json.loads((QA/'closure-fixture.json').read_text('utf8'))
access=json.loads(PRIVATE_ACCESS.read_text('utf8'))
def http(path,body=None,token=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    request=Request('http://127.0.0.1:4111'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    try:response=urlopen(request,timeout=15)
    except HTTPError as error:response=error
    with response:return response.status,json.load(response)
status,login=http('/api/auth/login',{'email':access['liquidador'],'password':access['password']})
assert status==200
token=login['data'].get('access_token',login['data'].get('token'))
auth=pg.query('SELECT auth_user_id FROM tbl_app_users WHERE id=%s',[fixture['user']])[0]['auth_user_id']
effective=permissions.for_user(str(auth))
assert effective.role_name=='Liquidador' and effective.can('tarifas.proformas','view') and not effective.can('tarifas.proformas','edit')
assert effective.country_filter==(fixture['country'],)
status,alerts=http('/api/v1/alerts/expirations',token=token)
expected=next(row['id'] for row in fixture['alerts'] if row['type']=='driver_license' and row['country']==fixture['country'])
assert status==200 and [row['entity_id'] for row in alerts['data']]==[expected]
report={'login':200,'role':'Liquidador','view':True,'edit':False,'country':fixture['country'],'alerts':alerts['data'],'negative_decisions':[]}
for label,expected_status in [('not-turn',403),('not-assigned',403),('foreign',404)]:
    case=fixture['proformas'][label]
    status,body=http('/api/tarifas/proformas/'+case['id']+'/decision',{'action':'approve','phaseId':case['phase']},token)
    assert status==expected_status,(label,status,body)
    report['negative_decisions'].append({'case':label,'status':status})
case=fixture['proformas']['approve']
assert http('/api/tarifas/proformas/'+case['id']+'/decision',{'action':'approve','phaseId':case['phase']})[0]==401
report['checks']=['Login real del Liquidador sin edición','HTTP entrega solo licencia del país autorizado','Sin contratos ni país ajeno','SinJWT401,fuera de turno403,no asignado403,país ajeno404; edición no concedida, sin prueba de anulación']
Path(__file__).with_name('reviewer-scope-http.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report))
