"""Data-model detail validation and a compact native diagram projection."""
CARDINALITY_LEFT = {'one': '||', 'zero-or-one': '|o', 'zero-or-many': '}o', 'one-or-many': '}|'}
CARDINALITY_RIGHT = {'one': '||', 'zero-or-one': 'o|', 'zero-or-many': 'o{', 'one-or-many': '|{'}


def check(model):
    errors = []
    entities = {e['id']: e for e in model['entities']}
    for item in [*model['entities'], *model['relations']]:
        detail = item.get('data_model')
        if not detail:
            continue
        label = item['id']+': data model '
        if (detail['completeness'] == 'partial') != bool(detail['gaps']):
            errors.append(label+'partial details require gaps; complete details cannot retain gaps')
        if detail['kind'] == 'table':
            fields = detail['fields']
            names = {f['name'] for f in fields}
            if len(names) != len(fields):
                errors.append(label+'duplicate field names')
            if not any(f.get('key') or f.get('primary_key') or f.get('foreign_key') for f in fields):
                errors.append(label+'select at least one key field for the diagram')
            if detail['completeness'] == 'complete' and any(f['nullable'] == 'unknown' for f in fields):
                errors.append(label+'unknown nullability requires partial details')
            for index in detail['indexes']:
                if set(index['fields']) - names:
                    errors.append(label+'index refers to unknown fields: '+index['name'])
                if not index['fields'] and not index.get('definition'):
                    errors.append(label+'expression index needs a definition')
        else:
            for endpoint in ('from', 'to'):
                table = entities.get(item[endpoint], {}).get('data_model', {})
                names = {f['name'] for f in table.get('fields', [])}
                if table.get('kind') != 'table' or set(detail[endpoint+'_fields']) - names:
                    errors.append(label+endpoint+' endpoint needs registered table fields')
            if detail['relationship_type'] == 'foreign-key':
                if not detail['foreign_key'] or not detail['from_fields'] or len(detail['from_fields']) != len(detail['to_fields']):
                    errors.append(label+'foreign key needs its definition and paired columns')
            elif detail['foreign_key'] is not None:
                errors.append(label+'logical/embedded relation cannot assert a database foreign key')
    return errors


def table_lines(alias, detail, escape):
    """Full details stay in the model; only keys appear in the native drawing."""
    lines = [f'!procedure D_{alias}()', f'entity "$N_{alias}" as {alias} {{']
    for field in detail['fields']:
        if not any(field.get(k) for k in ('key', 'primary_key', 'foreign_key')):
            continue
        markers = [name for key, name in [('primary_key', 'PK'), ('foreign_key', 'FK')] if field.get(key)]
        suffix = ' <<'+', '.join(markers)+'>>' if markers else ''
        required = '* ' if field['nullable'] is False else ''
        lines.append(' '+required+escape(field['name'])+' : '+escape(field['type'])+suffix)
    return [*lines, '}', '!endprocedure']


def connector(detail):
    # Logical/embedded links use a dashed line, database foreign keys a solid one.
    line = '--' if detail['relationship_type'] == 'foreign-key' else '..'
    return CARDINALITY_LEFT[detail['from_cardinality']]+line+CARDINALITY_RIGHT[detail['to_cardinality']]
