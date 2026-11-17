"""Static embedded SQL extraction must never execute project Python or SQL."""
import ast
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL / 'scripts'))
from lib.embedded_sql import extract

HAS_SQLGLOT = importlib.util.find_spec('sqlglot') is not None


class EmbeddedSqlSafetyTests(unittest.TestCase):
    def test_dynamic_calls_are_not_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'executed'
            source = f"import pathlib\nSQL = pathlib.Path({str(marker)!r}).write_text('bad')\n"
            result = extract(source, 'schema.py', 'SQL', 'sqlite')
            self.assertEqual(result['facts'], [])
            self.assertEqual(result['diagnostics'][0]['code'], 'embedded-sql-dynamic')
            self.assertFalse(marker.exists())

    def test_missing_reassigned_and_conditional_symbols_are_diagnostic(self):
        for source, symbol in [('SQL = "a"\nSQL = "b"', 'SQL'),
                               ('if flag:\n SQL = "CREATE TABLE t(a INT)"', 'SQL'),
                               ('SQL = "unused"', 'MISSING')]:
            with self.subTest(source=source):
                result = extract(source, 'schema.py', symbol, 'sqlite')
                self.assertEqual(result['facts'], [])
                self.assertTrue(result['diagnostics'])

    def test_formatted_call_and_parameter_are_not_inferred(self):
        source = '''NAME = "static"
class Saver:
    def setup(self, NAME):
        self.conn.execute(f"CREATE TABLE {NAME}(id INT)")
        self.conn.executescript("CREATE TABLE t(id INT)".format())
'''
        result = extract(source, 'schema.py', 'Saver.setup', 'sqlite')
        self.assertEqual(result['facts'], [])
        self.assertEqual([item['code'] for item in result['diagnostics']], ['embedded-sql-dynamic'] * 2)

    def test_shadowed_names_and_local_forward_references_are_not_static(self):
        cases = [
            ('SQL = "CREATE TABLE t(id INT)"\nimport other as SQL\n', 'SQL'),
            ('SQL = "CREATE TABLE t(id INT)"\ndef SQL(): pass\n', 'SQL'),
            ('class Saver:\n SQL = "CREATE TABLE t(id INT)"\n def setup(self):\n  conn.executescript(SQL)\n', 'Saver.setup'),
            ('def setup():\n conn.executescript(SQL)\n SQL = "CREATE TABLE t(id INT)"\n', 'setup'),
            ('SQL = "CREATE TABLE t(id INT)"\nclass Saver: pass\n', 'Saver.SQL'),
        ]
        for source, symbol in cases:
            with self.subTest(source=source):
                result = extract(source, 'schema.py', symbol, 'sqlite')
                self.assertEqual(result['facts'], [])
                self.assertTrue(result['diagnostics'])

    def test_parse_error_and_cycle_are_diagnostic(self):
        self.assertEqual(extract('not valid python!', 's.py', 'SQL', 'sqlite')['diagnostics'][0]['code'],
                         'embedded-python-parse-error')
        result = extract('A = B\nB = A', 's.py', 'A', 'sqlite')
        self.assertEqual(result['facts'], [])
        self.assertEqual(result['diagnostics'][0]['code'], 'embedded-sql-dynamic')


@unittest.skipUnless(HAS_SQLGLOT, 'optional SQLGlot is not installed')
class EmbeddedSqlTests(unittest.TestCase):
    def test_selected_method_maps_literal_statement_and_column_lines(self):
        source = '''class Saver:
    def setup(self):
        self.conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE t (
                id INT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
        self.conn.execute("ALTER TABLE t ADD extra TEXT")
        self.conn.execute("SELECT * FROM t")
        def unrelated():
            self.conn.execute("CREATE TABLE hidden(id INT)")
'''
        result = extract(source, 'schema.py', 'Saver.setup', 'sqlite')
        tables = [fact for fact in result['facts'] if fact['kind'] == 'table']
        self.assertEqual([fact['name'] for fact in tables], ['t'])
        self.assertEqual((tables[0]['line'], tables[0]['end_line']), (5, 8))
        value = next(fact for fact in result['facts'] if fact['kind'] == 'column' and fact['name'] == 'value')
        self.assertEqual((value['line'], value['end_line']), (7, 7))
        self.assertEqual(value['range_scope'], 'sql-token')
        self.assertEqual(value['embedded_symbol'], 'Saver.setup')
        self.assertEqual(value['backend'], 'sqlglot')
        self.assertEqual([item['line'] for item in result['diagnostics']], [4, 10])

    def test_static_names_fstrings_and_concatenation_use_explicit_expression_ranges(self):
        source = '''DEFAULT = '{"schema_version":1}'
HEAD = "CREATE TABLE t("
SQL = HEAD + f"""
    value TEXT DEFAULT '{DEFAULT}'
);"""
'''
        result = extract(source, 'schema.py', 'SQL', 'sqlite')
        self.assertEqual([item['code'] for item in result['diagnostics']], ['embedded-sql-enclosing-range'])
        self.assertTrue(all((fact['line'], fact['end_line']) == (3, 5) for fact in result['facts']))
        self.assertTrue(all(fact['range_scope'] == 'python-expression' for fact in result['facts']))
        value = next(fact for fact in result['facts'] if fact['kind'] == 'column')
        self.assertEqual(value['properties']['default'], "'{\"schema_version\":1}'")

    def test_name_alias_maps_to_literal_definition(self):
        source = 'SQL = "CREATE TABLE t(id INT)"\nALIAS = SQL\ndef setup():\n conn.executescript(ALIAS)\n'
        result = extract(source, 'schema.py', 'setup', 'sqlite')
        self.assertEqual(result['diagnostics'], [])
        self.assertTrue(all(fact['line'] == 1 for fact in result['facts']))

    def test_escaped_and_implicitly_concatenated_literals_are_enclosing_ranges(self):
        for source in ['SQL = "CREATE TABLE t(\\n id INT);"',
                       'SQL = ("CREATE TABLE "\n       "t(id INT)")']:
            with self.subTest(source=source):
                result = extract(source, 'schema.py', 'SQL', 'sqlite')
                self.assertTrue(result['facts'])
                self.assertEqual(result['diagnostics'][0]['code'], 'embedded-sql-enclosing-range')
                self.assertTrue(all(fact['range_scope'] == 'python-expression' for fact in result['facts']))

    def test_real_qwenpaw_schema_fstring(self):
        path = SKILL.parent / 'examples/QwenPaw/src/qwenpaw/hub/database.py'
        if not path.is_file():
            self.skipTest('QwenPaw example checkout unavailable')
        source = path.read_text()
        result = extract(source, str(path), '_SCHEMA_SQL', 'sqlite')
        tables = {fact['name'] for fact in result['facts'] if fact['kind'] == 'table'}
        self.assertEqual(tables, {'hub_schema', 'hub_tenants', 'hub_users', 'runtimes',
                                 'tenant_credentials', 'hub_settings', 'hub_audit_events', 'hub_resource_extensions'})
        self.assertEqual(len([fact for fact in result['facts'] if fact['kind'] == 'index']), 11)
        metadata = next(fact for fact in result['facts'] if fact['kind'] == 'column'
                        and fact['symbol'] == 'hub_settings.metadata_json')
        self.assertEqual(metadata['properties']['default'], "'{\"schema_version\":1}'")
        assignment = next(node for node in ast.parse(source).body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == '_SCHEMA_SQL' for target in node.targets))
        self.assertEqual((metadata['line'], metadata['end_line']),
                         (assignment.value.lineno, assignment.value.end_lineno))
        self.assertEqual(metadata['range_scope'], 'python-expression')

    def test_real_langgraph_setup_literal(self):
        path = SKILL.parent / 'examples/langgraph/libs/checkpoint-sqlite/langgraph/checkpoint/sqlite/__init__.py'
        if not path.is_file():
            self.skipTest('LangGraph example checkout unavailable')
        source = path.read_text()
        result = extract(source, str(path), 'SqliteSaver.setup', 'sqlite')
        tables = [fact for fact in result['facts'] if fact['kind'] == 'table']
        self.assertEqual({fact['name'] for fact in tables}, {'checkpoints', 'writes'})
        lines = source.splitlines()
        for table in tables:
            self.assertIn('CREATE TABLE IF NOT EXISTS ' + table['name'], lines[table['line'] - 1])
            self.assertEqual(table['range_scope'], 'sql-token')
        self.assertTrue(any('Alter' in item['message'] for item in result['diagnostics']))


if __name__ == '__main__':
    unittest.main()
