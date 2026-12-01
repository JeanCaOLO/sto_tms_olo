"""Lecturas y aceptación de preparación; no avanza los recorridos UI."""
import json
from qa_env import HERE, MANIFEST, connect

pg = connect()
ids = json.loads((HERE / 'fixture.json').read_text('utf-8'))['ids']
tarifas = json.loads((HERE / 'tarifas-fixture.json').read_text('utf-8'))['cases']
report = {'environment': json.loads(MANIFEST.read_text('utf-8')), 'checks': []}
with pg.transaction() as run:
    run('SET TRANSACTION READ ONLY')
    assert [str(row['id']) for row in run('SELECT id FROM tbl_organizations')] == [ids['organization']]
    assignments = run('SELECT * FROM vw_return_collection_assignments WHERE request_id=%s', [ids['request']])
    assert len(assignments) == 1 and str(assignments[0]['route_id']) == ids['route'], assignments
    assert str(assignments[0]['dispatch_guide_id']) == next(g['id'] for g in ids['guides'] if g['stop_type'] == 'collection')
    assert run('SELECT count(*) AS n FROM tbl_return_collection_results')[0]['n'] == 0
    assert run('SELECT count(*) AS n FROM tbl_returns')[0]['n'] == 0
    assert run('SELECT count(*) AS n FROM tbl_tracking_evidences')[0]['n'] == 0
    report['checks'].append({'V2': 'preparado, no recogido/recibido', 'assignments': assignments})
    for case in tarifas:
        trip = run('SELECT * FROM vw_tarifas_viajes WHERE id=%s', [case['route']])[0]
        records = run('SELECT id,currency,total_amount,status FROM tbl_tarifas_settlements WHERE trip_id=%s', [case['route']])
        assert trip['status'] == 'completed' and trip['dest_zone_id'] and trip['carrier_id']
        assert len(records) == (1 if case['lane'] == 'CLI' else 0), (case, records)
        report['checks'].append({'lane': case['lane'], 'currency': case['currency'], 'route': case['route'], 'settlements': records})
    report['checks'].append({'reservation_409_not_activated': not (HERE / 'balance-reserved.json').exists()})
(HERE / 'preparation-verified.json').write_text(json.dumps(report, default=str, indent=2), 'utf-8')
print(json.dumps(report, default=str))
