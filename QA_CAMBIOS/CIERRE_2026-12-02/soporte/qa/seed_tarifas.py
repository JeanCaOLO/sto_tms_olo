"""Tarifa fija completa para terceros. Dos carriles por moneda: CLI y UI independientes."""
import json
from datetime import date
from uuid import NAMESPACE_URL, uuid5

from qa_env import PRIVATE_ACCESS, HERE, connect

pg = connect()
fixture = json.loads((HERE / 'fixture.json').read_text('utf-8'))['ids']
org = fixture['organization']
assert [str(row['id']) for row in pg.query('SELECT id FROM tbl_organizations')] == [org]
assert not (HERE / 'tarifas-fixture.json').exists(), 'No repetir ni modificar carriles ya entregados'


def uid(label):
    return str(uuid5(NAMESPACE_URL, 'QA-CIERRE-20261202:TARIFAS:' + label))


def insert(run, table, label, **values):
    assert table.startswith('tbl_') and table.replace('_', '').isalnum()
    assert all(key.replace('_', '').isalnum() for key in values)
    values = {'id': uid(label), **values}
    columns = list(values)
    run('INSERT INTO ' + table + ' (' + ','.join('"' + key + '"' for key in columns) + ') VALUES (' +
        ','.join(['%s'] * len(columns)) + ')', [json.dumps(value) if isinstance(value, (dict, list)) else value for value in values.values()])
    return values['id']


report = {'marker': 'QA-CIERRE-20261202', 'cases': [], 'limits': ['Países QA sintéticos; no altera conversión VE/USD ni comprobantes históricos']}
with pg.transaction() as run:
    for currency, amount in [('USD', '125.50'), ('VES', '246.75'), ('CRC', '50000.00')]:
        country = insert(run, 'tbl_countries', currency, organization_id=org, code={'USD':'QU','VES':'QV','CRC':'QC'}[currency],
                         name='QA R02 ' + currency, currency=currency, timezone='America/Caracas')
        warehouse = insert(run, 'tbl_warehouses', currency + '-warehouse', organization_id=org, country_id=country,
                           code='Q' + currency, name='QA R02 almacén ' + currency, timezone='America/Caracas', latitude=9.93, longitude=-84.08)
        store = insert(run, 'tbl_stores', currency + '-store', organization_id=org, country_id=country, warehouse_id=warehouse,
                       name='QA R02 origen ' + currency, code='Q' + currency, address='Calle ficticia QA', city='Ciudad QA', latitude=9.93, longitude=-84.08, is_origin=True)
        zone = insert(run, 'tbl_zones', currency + '-zone', organization_id=org, country_id=country, code='QA', name='QA zona ' + currency)
        customer = insert(run, 'tbl_customers', currency + '-customer', organization_id=org, country_id=country,
                          warehouse_id=warehouse, code='Q' + currency, name='QA casa ' + currency)
        branch = insert(run, 'tbl_branches', currency + '-branch', customer_id=customer, external_code='QA', name='QA sucursal')
        final = insert(run, 'tbl_final_customers', currency + '-final', customer_id=customer, external_code='QA', name='QA destinatario', customer_type='MAYOREO')
        carrier = insert(run, 'tbl_carriers', currency + '-carrier', organization_id=org, country_id=country,
                         code='Q' + currency, name='QA transportista ' + currency, rate_type='FIXED', flat_rate_amount=amount)
        party = insert(run, 'tbl_tarifas_settlement_parties', currency + '-party', carrier_id=carrier, status='active')
        insert(run, 'tbl_tarifas_country_settings', currency + '-settings', country_id=country,
               rounding_decimals=2, rounding_mode='HALF_UP', overnight_threshold_hours=12)
        insert(run, 'tbl_tarifas_margin_policies', currency + '-margin', country_id=country,
               warn_below='0.15', critical_below='0.05', require_reason_below='0', block_on_loss=False)
        insert(run, 'tbl_tarifas_pricing_rules', currency + '-base', country_id=country, scope='COUNTRY',
               code='QA_BASE_' + currency, name='QA base fija ' + currency, stage='BASE', priority=10, stacking='SUM',
               conditions={'p': 'ALWAYS'}, expression={'op': 'FIXED', 'amount': amount}, is_adhoc=False,
               active=True, version=1, base_method='FIXED')
        insert(run, 'tbl_user_scopes', currency + '-admin-scope', app_user_id=fixture['admin_user'], country_id=country)
        for lane in ('CLI', 'UI'):
            label = currency + '-' + lane
            order = insert(run, 'tbl_orders', label + '-order', organization_id=org, customer_id=customer,
                           warehouse_id=warehouse, branch_id=branch, final_customer_id=final, order_number='QA-CIERRE-' + label, order_date=date.today(),
                           delivery_date=date.today(), total_amount='100000', total_weight=25, total_volume=1, total_items=1)
            line = insert(run, 'tbl_order_items', label + '-line', order_id=order, line_number=1,
                          product_code='QA-' + label, product_name='Producto sintético ' + label,
                          quantity=2, presentation='UNIDAD', weight=25, volume=1)
            route = insert(run, 'tbl_routes', label + '-route', organization_id=org, store_id=store,
                           carrier_id=carrier, driver_id=fixture['driver'], vehicle_id=fixture['vehicle'],
                           route_number='QA-CIERRE-' + label, route_date=date.today(), route_type_id=zone,
                           total_distance=10, total_stops=1, completed_stops=1, total_weight=25, total_volume=1,
                           status='Completada')
            guide = insert(run, 'tbl_dispatch_guides', label + '-guide', organization_id=org, route_id=route,
                           order_id=order, guide_number='QA-CIERRE-' + label, sequence_number=1,
                           status='Entregada', delivery_status='delivered')
            report['cases'].append(dict(currency=currency, expected=amount, lane=lane, country=country,
                                        carrier=carrier, party=party, order=order, order_item=line, route=route, guide=guide))
(HERE / 'tarifas-fixture.json').write_text(json.dumps(report, indent=2), 'utf-8')
print(json.dumps(report))
