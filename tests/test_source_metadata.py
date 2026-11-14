import csv
import json
from pathlib import Path

from app.core.config import Settings
from app.models.schemas import UserProfile
from app.services.package_engine import PackageEngine
from scripts.ml.export_source_metadata import parse_copy


def test_copy_parser_drops_content_and_preserves_unicode_line_separator():
    sql = 'COPY public."Articles" ("Id", "Duration", "Content") FROM stdin;\na\t5 минут\tprivate\u2028body\n\\.\n'
    assert parse_copy(sql) == {'Articles':[{'Id':'a','Duration':'5 минут'}]}


def test_verified_metadata_and_no_personal_fields():
    data = json.loads(Path('data/source_metadata.json').read_text())
    rows = list(csv.DictReader(Path('data/unified_catalog_clean.csv').open()))
    assert set(data['items']) == {r['item_id'] for r in rows}
    assert len(data['dump_sha256']) == 64
    assert all(set(v) == {'duration','industry_labels'} for v in data['items'].values())
    assert sum(bool(v['duration']) for v in data['items'].values()) == 1266


def test_source_industries_are_used_instead_of_keywords():
    engine = PackageEngine(Settings(_env_file=None,load_transformer=False))
    metadata = engine.raw.source_metadata
    assert metadata
    for n,item_id in enumerate(engine.raw.catalog.item_id):
        labels = set(metadata[item_id]['industry_labels'])
        fit = engine.raw._industry_fits['HoReCa'][n]
        if 'HoReСa' in labels:
            assert fit == 'specific'
        if not labels:
            assert fit == 'unknown'
    assert not any('keyword_inferred' in value for value in engine.degraded)
    response = engine.get_recommendations(UserProfile(need='route',cluster='launch_start',industry='horeca'))
    for card in response.block_1+response.block_2:
        assert card.duration == metadata[card.item_id]['duration']
