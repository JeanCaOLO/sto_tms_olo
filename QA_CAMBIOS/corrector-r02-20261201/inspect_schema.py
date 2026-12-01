import json
from qa_env import connect

pg = connect()
tables = ['tbl_routes', 'tbl_dispatch_guides', 'tbl_tarifas_country_settings', 'tbl_tarifas_margin_policies',
          'tbl_tarifas_pricing_rules', 'tbl_tarifas_settlement_parties', 'tbl_tarifas_cost_structures',
          'tbl_tarifas_cost_structure_rows', 'tbl_carriers']
for table in tables:
    rows = pg.query('SELECT column_name,data_type,is_nullable,column_default FROM information_schema.columns '
                    'WHERE table_schema=\'public\' AND table_name=%s ORDER BY ordinal_position', [table])
    print(json.dumps({'table': table, 'columns': rows}, default=str))
