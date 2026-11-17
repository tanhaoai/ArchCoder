import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    'sql_facts', Path(__file__).parents[2] / 'scripts/lib/sql_facts.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
HAS_SQLGLOT = importlib.util.find_spec('sqlglot') is not None


class SqlFactsAvailabilityTests(unittest.TestCase):
    def test_missing_dependency_is_explicit(self):
        with patch.object(MODULE.importlib, 'import_module', side_effect=ImportError):
            result = MODULE.extract('CREATE TABLE x(id INT)', 'x.sql', 'postgres')
        self.assertEqual(result['facts'], [])
        self.assertEqual(result['diagnostics'][0]['code'], 'parser-unavailable')

    def test_explicit_dialect_required(self):
        result = MODULE.extract('CREATE TABLE x(id INT)', 'x.sql', '')
        self.assertEqual(result['facts'], [])
        self.assertEqual(result['diagnostics'][0]['code'], 'unsupported-dialect')


@unittest.skipUnless(HAS_SQLGLOT, 'optional SQLGlot is not installed')
class SqlFactsTests(unittest.TestCase):
    def extract(self, text, dialect='postgres'):
        return MODULE.extract(text, 'schema.sql', dialect)

    def test_composite_keys_cascade_nullability_and_ranges(self):
        result = self.extract('''-- schema\nCREATE TABLE app.items (
  tenant_id INT,
  item_id BIGINT,
  parent_id BIGINT NOT NULL,
  label TEXT NULL DEFAULT 'a;b',
  PRIMARY KEY (tenant_id, item_id),
  CONSTRAINT parent_fk FOREIGN KEY (tenant_id, parent_id)
    REFERENCES app.parents (tenant_id, id) ON DELETE CASCADE ON UPDATE SET NULL
);''')
        self.assertEqual(result['diagnostics'], [])
        columns = {fact['name']: fact for fact in result['facts'] if fact['kind'] == 'column'}
        self.assertEqual(columns['tenant_id']['properties'], {
            'type': 'INT', 'nullable': False, 'primary_key': True, 'foreign_key': True})
        self.assertEqual(columns['item_id']['properties']['type'], 'BIGINT')
        self.assertFalse(columns['parent_id']['properties']['nullable'])
        self.assertTrue(columns['label']['properties']['nullable'])
        self.assertEqual(columns['label']['properties']['default'], "'a;b'")
        self.assertEqual((columns['parent_id']['line'], columns['parent_id']['end_line']), (5, 5))
        foreign_key = next(fact for fact in result['facts'] if fact['kind'] == 'foreign-key')
        properties = foreign_key['properties']
        self.assertEqual(properties['from_fields'], ['tenant_id', 'parent_id'])
        self.assertEqual(properties['to_table'], 'app.parents')
        self.assertEqual(properties['to_fields'], ['tenant_id', 'id'])
        self.assertEqual(properties['on_delete'], 'CASCADE')
        self.assertEqual(properties['on_update'], 'SET NULL')
        self.assertNotIn('multiplicity', properties)
        self.assertEqual((foreign_key['line'], foreign_key['end_line']), (8, 9))

    def test_sqlite_types_retain_dialect_affinity_and_definitions(self):
        result = self.extract('CREATE TABLE t(id INTEGER, title TEXT, payload BLOB);', 'sqlite')
        self.assertEqual(result['diagnostics'], [])
        columns = {fact['name']: fact['properties']['type'] for fact in result['facts']
                   if fact['kind'] == 'column'}
        self.assertEqual(columns, {'id': 'INTEGER', 'title': 'TEXT', 'payload': 'BLOB'})
        table = next(fact for fact in result['facts'] if fact['kind'] == 'table')
        self.assertIn('payload BLOB', table['properties']['sql'])
        self.assertNotIn('VARBINARY', table['properties']['sql'])

    def test_postgres_types_and_defaults_use_postgres_sql(self):
        result = self.extract("CREATE TABLE t(id INTEGER, data BYTEA, value TEXT DEFAULT 'X'::TEXT);")
        self.assertEqual(result['diagnostics'], [])
        columns = {fact['name']: fact['properties'] for fact in result['facts'] if fact['kind'] == 'column'}
        self.assertEqual(columns['id']['type'], 'INT')
        self.assertEqual(columns['data']['type'], 'BYTEA')
        self.assertEqual(columns['value']['type'], 'TEXT')
        self.assertEqual(columns['value']['default'], "CAST('X' AS TEXT)")

    def test_inline_reference_and_sqlite_primary_key_are_conservative(self):
        result = self.extract('CREATE TABLE t (id INTEGER PRIMARY KEY, code TEXT PRIMARY KEY, '
                              'parent INT REFERENCES p(id) ON DELETE RESTRICT, n INT NOT NULL);', 'sqlite')
        self.assertEqual(result['diagnostics'], [])
        columns = {fact['name']: fact['properties'] for fact in result['facts'] if fact['kind'] == 'column'}
        self.assertEqual(columns['id']['nullable'], 'unknown')
        self.assertEqual(columns['code']['nullable'], 'unknown')
        self.assertTrue(columns['parent']['foreign_key'])
        self.assertFalse(columns['n']['nullable'])
        foreign_key = next(fact for fact in result['facts'] if fact['kind'] == 'foreign-key')
        self.assertEqual(foreign_key['properties']['on_delete'], 'RESTRICT')

    def test_sql_server_default_nullability_is_unknown(self):
        result = self.extract('CREATE TABLE t (a INT, b INT NULL, c INT NOT NULL, id INT PRIMARY KEY)', 'tsql')
        columns = {fact['name']: fact['properties'] for fact in result['facts'] if fact['kind'] == 'column'}
        self.assertEqual(columns['a']['nullable'], 'unknown')
        self.assertTrue(columns['b']['nullable'])
        self.assertFalse(columns['c']['nullable'])
        self.assertFalse(columns['id']['nullable'])

    def test_composite_unique_partial_expression_indexes_and_constraints(self):
        result = self.extract('''CREATE TABLE t (a INT, b TEXT, UNIQUE(a,b), CHECK(a > 0));
CREATE UNIQUE INDEX ix ON t (a ASC, lower(b) DESC) WHERE a > 0;''')
        self.assertEqual(result['diagnostics'], [])
        index = next(fact for fact in result['facts'] if fact['kind'] == 'index')
        self.assertEqual(index['name'], 'ix')
        self.assertEqual(index['owner'], 't')
        self.assertEqual(index['line'], 2)
        self.assertTrue(index['properties']['unique'])
        self.assertEqual(index['properties']['fields'], ['a', 'b'])
        self.assertIn('LOWER(b)', index['properties']['expressions'][1])
        self.assertIn('DESC', index['properties']['expressions'][1])
        self.assertIn('WHERE a > 0', index['properties']['sql'])
        self.assertEqual(index['properties']['where'], 'a > 0')
        unique = next(fact for fact in result['facts'] if fact['properties'].get('constraint_kind') == 'unique')
        self.assertEqual(unique['properties']['fields'], ['a', 'b'])

    def test_expression_indexes_retain_definitions_and_only_reference_columns(self):
        result = self.extract('CREATE INDEX mixed ON t (lower(title), (a + b + a)); '
                              'CREATE INDEX constant ON t ((1));')
        self.assertEqual(result['diagnostics'], [])
        indexes = {fact['name']: fact['properties'] for fact in result['facts']}
        self.assertEqual(indexes['mixed']['fields'], ['title', 'a', 'b'])
        self.assertIn('LOWER(title)', indexes['mixed']['sql'])
        self.assertEqual(indexes['constant']['fields'], [])
        self.assertTrue(indexes['constant']['sql'])

    def test_inline_expression_index_uses_column_references(self):
        result = self.extract('CREATE TABLE t(title TEXT, INDEX ix ((lower(title))));', 'mysql')
        self.assertEqual(result['diagnostics'], [])
        index = next(fact for fact in result['facts'] if fact['kind'] == 'index')
        self.assertEqual(index['properties']['fields'], ['title'])
        self.assertIn('LOWER(title)', index['properties']['sql'])

    def test_unsupported_statements_and_constraints_keep_partial_facts(self):
        result = self.extract('''CREATE TABLE t (a INT, EXCLUDE USING gist (a WITH =));
ALTER TABLE t ADD b TEXT;
EXECUTE 'CREATE TABLE hidden(id INT)';
CREATE TABLE ok (id INT);''')
        self.assertEqual([fact['name'] for fact in result['facts'] if fact['kind'] == 'table'], ['t', 'ok'])
        codes = [item['code'] for item in result['diagnostics']]
        self.assertIn('unsupported-constraint', codes)
        self.assertEqual(codes.count('unsupported-statement'), 2)
        self.assertTrue(all(item['path'] == 'schema.sql' for item in result['diagnostics']))

    def test_unquoted_procedure_body_is_never_promoted_to_facts(self):
        result = self.extract('CREATE PROCEDURE p() BEGIN SELECT 1; CREATE TABLE hidden(id INT); END;', 'mysql')
        self.assertEqual(result['facts'], [])
        self.assertEqual(result['diagnostics'][0]['code'], 'unsupported-procedural-sql')

    def test_unknown_dialect_and_parse_failures(self):
        self.assertEqual(self.extract('SELECT 1', 'not-a-dialect')['diagnostics'][0]['code'], 'unsupported-dialect')
        result = self.extract('CREATE TABLE broken(id INT NOT); CREATE TABLE good(id INT);')
        self.assertIn('sql-parse-error', [item['code'] for item in result['diagnostics']])
        self.assertTrue(any(fact['name'] == 'good' for fact in result['facts']))
        self.assertEqual(self.extract("CREATE TABLE t(a TEXT DEFAULT 'unterminated)")['diagnostics'][0]['code'], 'sql-token-error')

    def test_unnamed_constraint_identity_survives_reordering(self):
        first = self.extract('CREATE TABLE t(a INT REFERENCES p(id), b INT CHECK (b > 0));')
        second = self.extract('CREATE TABLE t(b INT CHECK (b > 0), a INT REFERENCES p(id));')
        self.assertEqual({fact['symbol'] for fact in first['facts']}, {fact['symbol'] for fact in second['facts']})

    def test_implicit_or_unknown_column_constraints_do_not_claim_nullable(self):
        result = self.extract('CREATE TABLE t(id SERIAL, other INT GENERATED ALWAYS AS IDENTITY);')
        columns = [fact for fact in result['facts'] if fact['kind'] == 'column']
        self.assertTrue(all(fact['properties']['nullable'] == 'unknown' for fact in columns))
        self.assertEqual({item['code'] for item in result['diagnostics']},
                         {'unresolved-type-semantics', 'unsupported-constraint'})

    def test_postgres_unquoted_names_match_across_tables_indexes_and_keys(self):
        result = self.extract("""CREATE TABLE APP.Parents (ID INT PRIMARY KEY);
CREATE TABLE App.Jobs (
  ID INT,
  ParentID INT,
  Title TEXT DEFAULT 'MiXeD',
  CONSTRAINT JobPK PRIMARY KEY (id),
  CONSTRAINT ParentFK FOREIGN KEY (parentid) REFERENCES app.PARENTS (id)
);
CREATE INDEX JobTitle ON app.jobs (lower(TITLE), ParentId) WHERE ID > 0;""")
        self.assertEqual(result['diagnostics'], [])
        tables = {fact['symbol']: fact for fact in result['facts'] if fact['kind'] == 'table'}
        self.assertEqual(set(tables), {'app.parents', 'app.jobs'})
        self.assertEqual((tables['app.jobs']['line'], tables['app.jobs']['end_line']), (2, 8))
        columns = {fact['name']: fact for fact in result['facts']
                   if fact['kind'] == 'column' and fact['owner'] == 'app.jobs'}
        self.assertTrue(columns['id']['properties']['primary_key'])
        self.assertTrue(columns['parentid']['properties']['foreign_key'])
        self.assertEqual(columns['title']['properties']['default'], "'MiXeD'")
        self.assertEqual((columns['parentid']['line'], columns['parentid']['end_line']), (4, 4))
        foreign_key = next(fact for fact in result['facts'] if fact['kind'] == 'foreign-key')
        self.assertEqual(foreign_key['name'], 'parentfk')
        self.assertEqual(foreign_key['properties']['from_fields'], ['parentid'])
        self.assertEqual(foreign_key['properties']['to_table'], 'app.parents')
        self.assertEqual(foreign_key['properties']['to_fields'], ['id'])
        index = next(fact for fact in result['facts'] if fact['kind'] == 'index')
        self.assertEqual(index['name'], 'jobtitle')
        self.assertEqual(index['owner'], tables['app.jobs']['symbol'])
        self.assertEqual(index['properties']['fields'], ['title', 'parentid'])
        self.assertEqual(index['properties']['where'], 'id > 0')
        self.assertEqual((index['line'], index['end_line']), (9, 9))

    def test_postgres_quoted_case_remains_distinct(self):
        result = self.extract('CREATE TABLE Jobs (ID INT PRIMARY KEY); '
                              'CREATE TABLE "Jobs" ("ID" INT PRIMARY KEY, id INT REFERENCES JOBS (Id)); '
                              'CREATE INDEX "MixedIndex" ON "Jobs" ("ID", ID); '
                              'CREATE TABLE Ref (Id INT REFERENCES "Jobs" ("ID"));')
        self.assertEqual(result['diagnostics'], [])
        tables = {fact['symbol'] for fact in result['facts'] if fact['kind'] == 'table'}
        self.assertEqual(tables, {'jobs', '"Jobs"', 'ref'})
        columns = {fact['name']: fact for fact in result['facts']
                   if fact['kind'] == 'column' and fact['owner'] == '"Jobs"'}
        self.assertEqual(set(columns), {'ID', 'id'})
        self.assertEqual(columns['ID']['symbol'], '"Jobs"."ID"')
        self.assertTrue(columns['ID']['properties']['primary_key'])
        self.assertFalse(columns['id']['properties']['primary_key'])
        self.assertTrue(columns['id']['properties']['foreign_key'])
        index = next(fact for fact in result['facts'] if fact['kind'] == 'index')
        self.assertEqual(index['name'], 'MixedIndex')
        self.assertEqual(index['owner'], '"Jobs"')
        self.assertEqual(index['properties']['fields'], ['ID', 'id'])
        reference = next(fact for fact in result['facts']
                         if fact['kind'] == 'foreign-key' and fact['owner'] == 'ref')
        self.assertEqual(reference['properties']['to_table'], '"Jobs"')
        self.assertEqual(reference['properties']['to_fields'], ['ID'])

    def test_quoted_identifiers_and_multistatement_ranges(self):
        result = self.extract('CREATE TABLE "a.b" ("x.y" INT);\n\nCREATE TABLE other(id INT);')
        column = next(fact for fact in result['facts'] if fact['name'] == 'x.y')
        self.assertEqual(column['symbol'], '"a.b"."x.y"')
        other = next(fact for fact in result['facts'] if fact['kind'] == 'table' and fact['name'] == 'other')
        self.assertEqual((other['line'], other['end_line']), (3, 3))


if __name__ == '__main__':
    unittest.main()
