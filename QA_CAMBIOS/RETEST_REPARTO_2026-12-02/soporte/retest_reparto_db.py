"""Retest acotado: inserta únicamente carriles nuevos en el contenedor QA verificado."""
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'TMS AHORA SI/QA_CAMBIOS/cierre-20261202'
OUT = ROOT / 'TMS AHORA SI/QA_CAMBIOS/RETEST_REPARTO_2026-12-02'
sys.path.insert(0, str(QA))
from qa_env import connect

pg = connect()
OUT.mkdir(exist_ok=True)
base = next(c for c in json.loads((QA/'tarifas-fixture.json').read_text())['cases'] if c['currency']=='USD' and c['lane']=='CLI')
org = json.loads((QA/'fixture.json').read_text())['ids']['organization']
assert pg.query('SELECT id::text AS id FROM tbl_organizations') == [{'id':org}]

def digest(rows):
    return hashlib.sha256(json.dumps(rows,default=str,sort_keys=True).encode()).hexdigest()

def snapshot():
    # Todos los registros existentes, salvo los IDs nuevos de esta intervención.
    manifest = json.loads((OUT/'fixture.json').read_text()) if (OUT/'fixture.json').exists() else {}
    excluded = set(manifest.get('new_ids',[]))
    tables = ['tbl_routes','tbl_orders','tbl_order_items','tbl_dispatch_guides','tbl_carriers',
              'tbl_tarifas_settlement_parties','tbl_tarifas_settlements','tbl_tarifas_trip_tender_awards']
    result = {}
    for table in tables:
        rows = pg.query('SELECT * FROM '+table+' ORDER BY id')
        original = [r for r in rows if str(r['id']) not in excluded]
        result[table] = {'count':len(original),'sha256':digest(original)}
        if table=='tbl_tarifas_settlements':
            result['settlements']=[{'id':str(r['id']),'trip_id':str(r['trip_id']),'number':r['number']} for r in rows]
    return result

mode=sys.argv[1]
if mode=='prepare':
    assert not (OUT/'fixture.json').exists(), 'No repetir preparación'
    before=snapshot()
    marker='QA-REPARTO-20261202-'+uuid4().hex[:8].upper()
    report={'marker':marker,'base':'3aa86378f7ec17d3923603f14bf5b7220c318859','new_ids':[], 'cases':{}}
    def clone(run,table,source,**changes):
        rows=run('SELECT * FROM '+table+' WHERE id=%s',[source]); assert len(rows)==1
        row=dict(rows[0]); row.update(changes); row['id']=str(uuid4())
        columns=list(row)
        run('INSERT INTO '+table+' ('+','.join('"'+c+'"' for c in columns)+') VALUES ('+','.join(['%s']*len(columns))+')',
            [json.dumps(row[c]) if isinstance(row[c],(dict,list)) else row[c] for c in columns])
        report['new_ids'].append(row['id']); return row['id']
    with pg.transaction() as run:
        carrier=clone(run,'tbl_carriers',base['carrier'],code=marker,name=marker+' TENDERING',is_flota_propia=False,rate_type='TENDERING',flat_rate_amount=None)
        party=clone(run,'tbl_tarifas_settlement_parties',base['party'],carrier_id=carrier)
        for label in ['tendering','valid']:
            order=clone(run,'tbl_orders',base['order'],order_number=marker+'-'+label)
            item=clone(run,'tbl_order_items',base['order_item'],order_id=order,product_code=marker+'-'+label)
            route=clone(run,'tbl_routes',base['route'],carrier_id=carrier if label=='tendering' else base['carrier'],route_number=marker+'-'+label.upper())
            guide=clone(run,'tbl_dispatch_guides',base['guide'],route_id=route,order_id=order,guide_number=marker+'-'+label)
            assert not run('SELECT id FROM tbl_tarifas_settlements WHERE trip_id=%s',[route])
            assert not run('SELECT id FROM tbl_tarifas_trip_tender_awards WHERE trip_id=%s',[route])
            report['cases'][label]={'route':route,'number':marker+'-'+label.upper(),'order':order,'item':item,'guide':guide,'carrier':carrier if label=='tendering' else base['carrier']}
    (OUT/'fixture.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    assert snapshot()==before, 'Una fila anterior cambió'
    (OUT/'before.json').write_text(json.dumps(before,indent=2),encoding='utf8')
    print(json.dumps(report))
elif mode=='verify':
    before=json.loads((OUT/'before.json').read_text())
    after=snapshot(); assert before==after, 'Cambió persistencia anterior'
    report=json.loads((OUT/'fixture.json').read_text())
    checks=[]
    for label,c in report['cases'].items():
        rows=pg.query('SELECT r.id,r.status,c.rate_type,c.is_flota_propia,g.order_id,g.delivery_status FROM tbl_routes r JOIN tbl_carriers c ON c.id=r.carrier_id JOIN tbl_dispatch_guides g ON g.route_id=r.id WHERE r.id=%s',[c['route']])
        assert len(rows)==1 and rows[0]['status']=='Completada' and rows[0]['delivery_status']=='delivered'
        assert not pg.query('SELECT id FROM tbl_tarifas_settlements WHERE trip_id=%s',[c['route']])
        assert not pg.query('SELECT id FROM tbl_tarifas_trip_tender_awards WHERE trip_id=%s',[c['route']])
        checks.append({'case':label,'route':c['route'],'rows':rows})
    result={'original_rows_unchanged':True,'zero_new_settlements':True,'checks':checks,'after':after}
    (OUT/'persistence.json').write_text(json.dumps(result,indent=2,default=str),encoding='utf8')
    print(json.dumps(result,default=str))
else:
    raise SystemExit('Modo desconocido')
