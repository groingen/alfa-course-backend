"""Export only durations and classification labels from a local PostgreSQL backup."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

CONTENT = {'article':'Articles','course':'Courses','document':'Documents','podcast':'Podcasts',
           'webinar':'Webinars','glossary':'Glossary','calculator':'Calculators'}


def parse_copy(sql: str) -> dict[str, list[dict]]:
    tables = {}
    for name, cols, body in re.findall(r'COPY public\."([^"]+)" \((.*?)\) FROM stdin;\n(.*?)\n\\\.', sql, re.S):
        names = [c.strip().strip('"') for c in cols.split(',')]
        keep = {'Id','Duration'} if name in CONTENT.values() else {'Id','EntityId','ContentSettingsId','IndustryId','Title'}
        rows = []
        for line in body.split('\n'):
            values = line.split('\t')
            if len(values) != len(names):
                raise ValueError(f'{name}: invalid COPY row')
            row = {k:None if v == r'\N' else v for k,v in zip(names,values) if k in keep}
            rows.append(row)
        tables[name] = rows
    return tables


def build(catalog: list[dict], tables: dict, dump_sha256: str) -> dict:
    by_kind = {kind:{row['Id']:row for row in tables[name]} for kind,name in CONTENT.items()}
    settings = {row['Id']:row['EntityId'] for row in tables['ContentSettings']}
    industries = {row['Id']:row['Title'].strip() for row in tables['Industries']}
    labels = {}
    for row in tables['ContentSettingsIndustries']:
        entity = settings[row['ContentSettingsId']]
        labels.setdefault(entity, set()).add(industries[row['IndustryId']])
    items = {}
    for row in catalog:
        source = by_kind[row['item_type']][row['item_id']]
        items[row['item_id']] = {'duration':source.get('Duration'),
                                 'industry_labels':sorted(labels.get(row['item_id'],set()))}
    return {'source':'alfa_course_hackathon.backup', 'dump_sha256':dump_sha256,
            'catalog_item_id_sha256':hashlib.sha256('\n'.join(r['item_id'] for r in catalog).encode()).hexdigest(),
            'items':items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, default=Path('data/unified_catalog_clean.csv'))
    parser.add_argument('--output', type=Path, default=Path('data/source_metadata.json'))
    parser.add_argument('--docker', action='store_true', help='Use official postgres:18 instead of installed pg_restore')
    args = parser.parse_args()
    selected = [*CONTENT.values(),'ContentSettings','ContentSettingsIndustries','Industries']
    if args.docker:
        command = ['docker','run','--rm','--network','none','--mount',
                   f'type=bind,source={args.backup.resolve()},target=/input.backup,readonly',
                   'postgres:18','pg_restore']
        backup_path = '/input.backup'
    else:
        command, backup_path = ['pg_restore'], str(args.backup)
    command += ['--data-only','-f','-']
    for table in selected:
        command += ['-t',table]
    sql = subprocess.check_output(command+[backup_path],text=True)
    with args.catalog.open(encoding='utf-8-sig',newline='') as stream:
        catalog = list(csv.DictReader(stream))
    metadata = build(catalog,parse_copy(sql),hashlib.sha256(args.backup.read_bytes()).hexdigest())
    args.output.write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'items':len(metadata['items']),
                      'with_duration':sum(bool(r['duration']) for r in metadata['items'].values()),
                      'with_labels':sum(bool(r['industry_labels']) for r in metadata['items'].values())}))


if __name__ == '__main__':
    main()
