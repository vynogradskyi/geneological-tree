"""Validation of Data/Information records (schema subset + family-tree consistency).

Every refusal is a ValidationError: a ValueError with the Polish message shown to the owner and a stable `code`
(STORY-024). The codes are part of the write contract: the platform API answers 400 {error: 'validation', code}
and tests/fixtures/firestore/write-cases.json expects the same code from the Python and TypeScript implementations.
The order of the checks below is part of the contract too (the first failing check names the code).
"""
from datetime import date
import json
import re


class ValidationError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def validate_schema(data, schema, rule=None, path='dane'):
    """JSON Schema subset used by the project schemas: $ref, anyOf, type, const, enum, required, properties,
    additionalProperties (false or a schema for map values), propertyNames (STORY-037: the keys of the export maps), items, min/maxItems, uniqueItems, min/maxLength
    (Unicode code points, as JSON Schema and Ajv count them), pattern, minimum/maximum."""
    def resolve(rule):
        while '$ref' in rule:
            target = schema
            for part in rule['$ref'].removeprefix('#/').split('/'):
                target = target[part]
            rule = target
        return rule

    def check(value, rule, path):
        if '$ref' in rule:
            return check(value, resolve(rule), path)
        if 'anyOf' in rule:
            # An object whose "type" selects exactly one option (story body segments) is checked against that option,
            # so the error names the field (body[1].personId), not only the segment.
            if isinstance(value, dict) and 'type' in value:
                chosen = [option for option in rule['anyOf']
                          if resolve(option).get('properties', {}).get('type', {}).get('const', object()) == value['type']]
                if len(chosen) == 1:
                    return check(value, chosen[0], path)
            for option in rule['anyOf']:
                try:
                    check(value, option, path)
                    return
                except ValueError:
                    pass
            raise ValidationError('schema', f'{path}: nieprawidłowa wartość.')
        kinds = rule.get('type', [])
        kinds = [kinds] if isinstance(kinds, str) else kinds
        matches = {'object': isinstance(value, dict), 'array': isinstance(value, list),
                   'string': isinstance(value, str), 'null': value is None,
                   'integer': type(value) is int, 'boolean': type(value) is bool}
        if kinds and not any(matches[k] for k in kinds):
            raise ValidationError('schema', f'{path}: nieprawidłowy typ danych.')
        if 'const' in rule and value != rule['const'] or 'enum' in rule and value not in rule['enum']:
            raise ValidationError('schema', f'{path}: niedozwolona wartość.')
        if isinstance(value, dict):
            missing = [key for key in rule.get('required', []) if key not in value]
            if missing:
                raise ValidationError('schema', f'brakuje wymaganych pól: {", ".join(f"{path}.{key}" for key in missing)}.')
            props = rule.get('properties', {})
            extra = rule.get('additionalProperties')
            if extra is False and not value.keys() <= props.keys():
                unknown = sorted(value.keys() - props.keys())
                raise ValidationError('schema', f'nierozpoznane pole: {", ".join(f"{path}.{key}" for key in unknown)}.')
            if 'propertyNames' in rule:
                for key in value:
                    check(key, rule['propertyNames'], f'{path}.{key}')
            for key in value.keys() & props.keys():
                check(value[key], props[key], f'{path}.{key}')
            if isinstance(extra, dict):
                for key in value.keys() - props.keys():
                    check(value[key], extra, f'{path}.{key}')
        if isinstance(value, list):
            if len(value) < rule.get('minItems', 0) or len(value) > rule.get('maxItems', len(value)):
                raise ValidationError('schema', f'{path}: nieprawidłowa liczba elementów.')
            if rule.get('uniqueItems') and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
                raise ValidationError('schema', f'{path}: powtórzony element.')
            for i, item in enumerate(value):
                if 'items' in rule:
                    check(item, rule['items'], f'{path}[{i}]')
        if isinstance(value, str):
            if len(value) < rule.get('minLength', 0) or len(value) > rule.get('maxLength', len(value)) \
                    or 'pattern' in rule and not re.search(rule['pattern'], value):
                raise ValidationError('schema', f'{path}: nieprawidłowy format.')
        if type(value) is int and not rule.get('minimum', value) <= value <= rule.get('maximum', value):
            raise ValidationError('schema', f'{path}: liczba poza zakresem.')
    check(data, schema if rule is None else rule, path)


def validate_document(data, schema):
    validate_schema(data, schema)
    people = {p['id']: p for p in data['people']}
    if len(people) != len(data['people']):
        raise ValidationError('duplicate_id', 'Identyfikatory osób muszą być unikalne.')
    if data['rootPersonId'] not in people:
        raise ValidationError('root_missing', 'Nie znaleziono osoby głównej.')
    for p in people.values():
        pid = p['id']
        if p['Mommy'] is not None and p['Mommy'] == p['Daddy']:
            raise ValidationError('parent_invalid', 'Matka i ojciec muszą być różnymi osobami.')
        for field in ('Mommy', 'Daddy'):
            if p[field] is not None and (p[field] not in people or p[field] == pid):
                raise ValidationError('unknown_reference' if p[field] not in people else 'parent_invalid',
                                      'Nieprawidłowe powiązanie z rodzicem.')
        for sibling in p['siblings']:
            if sibling not in people or sibling == pid or pid not in people[sibling]['siblings']:
                raise ValidationError('unknown_reference' if sibling not in people else 'sibling_invalid',
                                      'Nieprawidłowe powiązanie rodzeństwa.')
        for prefix in ('birth', 'death'):
            value, year = p[prefix+'Date'], p[prefix+'Year']
            if (value is None) != (year is None) or value and int(value[:4]) != year:
                raise ValidationError('year_mismatch', 'Rok i data muszą być zgodne.')
            if value:
                try:
                    date.fromisoformat(value + ('-01-01' if len(value) == 4 else '-01' if len(value) == 7 else ''))
                except ValueError:
                    raise ValidationError('date_invalid', 'Nieprawidłowa data w kalendarzu.')
        if p['isLiving'] is True and (p['deathDate'] or p.get('deathDateNote')):
            raise ValidationError('living_with_death', 'Osoba żyjąca nie może mieć daty ani opisu śmierci.')
        if p['birthDate'] and p['deathDate'] and p['birthDate'] > p['deathDate']:
            raise ValidationError('death_before_birth', 'Data śmierci nie może poprzedzać daty urodzenia.')
    def visit(pid, path):
        if pid in path:
            raise ValidationError('cycle', 'Ta zmiana tworzy cykl: osoba nie może być własnym przodkiem.')
        for field in ('Mommy', 'Daddy'):
            if people[pid][field]:
                visit(people[pid][field], path | {pid})
    for pid in people:
        visit(pid, set())
    relation_ids = {r['id'] for r in data['relationships']}
    if len(relation_ids) != len(data['relationships']):
        raise ValidationError('marriage_id_taken', 'Identyfikatory małżeństw muszą być unikalne.')
    for r in data['relationships']:
        if len(set(r['personIds'])) != 2 or any(pid not in people for pid in r['personIds']):
            raise ValidationError('unknown_reference' if any(pid not in people for pid in r['personIds']) else 'marriage_invalid',
                                  'Nieprawidłowi uczestnicy małżeństwa.')
        if r['startYear'] and r['endYear'] and r['startYear'] > r['endYear']:
            raise ValidationError('marriage_invalid', 'Koniec małżeństwa nie może poprzedzać początku.')
        if r['previousRelationshipId'] and (r['previousRelationshipId'] not in relation_ids or r['previousRelationshipId'] == r['id']):
            raise ValidationError('marriage_invalid', 'Nieprawidłowe poprzednie małżeństwo.')
    if data['language'] == 'pl' and re.search('[\u0400-\u04ff]', json.dumps(data, ensure_ascii=False)):
        raise ValidationError('cyrillic_in_polish', 'Dane należy zapisać po polsku lub zatwierdzoną pisownią łacińską.')
