"""Contraste final READ ONLY tras los recorridos UI independientes de cierre."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'TMS AHORA SI/QA_CAMBIOS/cierre-20261202'
sys.path.insert(0,str(QA))
from qa_env import connect,PRIVATE_ACCESS
pg=connect()
access=json.loads(PRIVATE_ACCESS.read_text('utf8'))
cases=json.loads((QA/'tarifas-fixture.json').read_text('utf8'))['cases']
fixture=json.loads((QA/'closure-fixture.json').read_text('utf8'))
report={'settlements':[],'proformas':[],'checks':[]}
with pg.transaction() as run:
    run('SET TRANSACTION READ ONLY')
    for case in cases:
        rows=run('SELECT * FROM tbl_tarifas_settlements WHERE trip_id=%s ORDER BY created_at',[case['route']])
        if case['lane']=='CLI':
            assert rows==[], 'No consumir carril CLI en este retest'
            continue
        assert len(rows)==1,(case['currency'],len(rows))
        row=rows[0]
        assert row['currency']==case['currency'] and Decimal(str(row['total_amount']))==Decimal(case['expected'])
        assert row['superseded_by'] is None
        orders=row['orders'];allocation=row['allocation']
        assert len(orders)==1 and orders[0]['orderId']==case['order']
        assert allocation['currency']==case['currency'] and len(allocation['shares'])==1
        assert Decimal(str(allocation['total']))==Decimal(case['expected'])
        assert sum(Decimal(str(share['amount'])) for share in allocation['shares'])==Decimal(case['expected'])
        assert allocation['shares'][0]['orders']==1
        report['settlements'].append({'currency':row['currency'],'trip_id':case['route'],'id':row['id'],'number':row['number'],
            'total':str(row['total_amount']),'status':row['status'],'orders':orders,'allocation':allocation,
            'snapshot_sha256':hashlib.sha256(json.dumps(row,default=str,sort_keys=True).encode()).hexdigest()})
    for label,expected_state,phase_state in [('approve','Aprobado','aprobada'),('reject','Borrador','rechazada')]:
        case=fixture['proformas'][label]
        row=run('SELECT id,status FROM tbl_tarifas_proformas WHERE id=%s',[case['id']])[0]
        phases=run('SELECT id,state,decided_by,decided_at,comment FROM tbl_tarifas_proforma_phases WHERE proforma_id=%s ORDER BY position',[case['id']])
        assert row['status']==expected_state and len(phases)==2
        assert phases[0]['state']=='aprobada' and phases[0]['decided_by'] is None
        assert phases[1]['state']==phase_state and phases[1]['decided_by']==fixture['email'] and phases[1]['decided_at'] is not None
        audit=run('SELECT action,user_name,role FROM tbl_tarifas_audit_log WHERE entity_id=%s AND action=%s',[case['id'],label])
        assert len(audit)==1 and audit[0]['user_name']==fixture['email'] and audit[0]['role']=='Liquidador'
        claims=run('SELECT status,reason FROM tbl_tarifas_proforma_claims WHERE proforma_id=%s',[case['id']])
        assert (label=='approve' and not claims) or (label=='reject' and len(claims)==1 and claims[0]['status']=='abierto' and claims[0]['reason'])
        report['proformas'].append({'case':label,'id':case['id'],'status':row['status'],'phases':phases,'audit':audit,'claims':claims})
    crc_number=next(row['number'] for row in report['settlements'] if row['currency']=='CRC')
    report['integrated_assignment_audit']=[]
    for label in ['not-turn','not-assigned','foreign']:
        case=fixture['proformas'][label]
        phase=run('SELECT state,decided_by,decided_at FROM tbl_tarifas_proforma_phases WHERE id=%s',[case['phase']])[0]
        assert phase=={'state':'pendiente','decided_by':None,'decided_at':None}
        audit=run('SELECT action,user_name,role,reason,after FROM tbl_tarifas_audit_log WHERE entity_id=%s',[case['id']])
        assert not any(row['action'].lower() in ('approve','reject') for row in audit)
        if label=='not-turn':
            # La emisión CRC del administrador se asigna legítimamente a esta proforma abierta.
            # No es una decisión del Liquidador ni una mutación causada por el intento403.
            assert len(audit)==1
            event=audit[0]
            assert event['action']=='UPDATE' and event['user_name']==access['admin'] and event['role']=='SuperAdministrador'
            assert event['reason']=='Liquidación agregada automáticamente' and event['after']['added']==[crc_number]
            report['integrated_assignment_audit']=audit
        else:
            assert audit==[]
    for route in fixture['reparto'].values():
        assert run('SELECT id FROM tbl_tarifas_settlements WHERE trip_id=%s',[route])==[], 'Caso bloqueado emitido'
report['checks']=['Una emisión UI por moneda; cero versiones adicionales','Totales y monedas exactos, sin conversiones',
    'Pedidos y reparto congelados coherentes','Decisiones Liquidador con actor y auditoría únicos',
    'Rechazo conserva reclamo abierto','Negativos y casos de bloqueo sin mutación']
Path(__file__).with_name('reviewer-final-proof.json').write_text(json.dumps(report,default=str,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'checks':report['checks'],'settlements':len(report['settlements']),'proformas':len(report['proformas'])},ensure_ascii=False))
