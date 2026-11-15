"""Exhaustive questionnaire/level HTTP check against a running real API.

Run: python -m scripts.audit_api --url http://127.0.0.1:8000
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from time import perf_counter
from typing import get_args

import httpx

from app.models.schemas import Cluster, Industry, Level, RecommendationsResponse, BrowseResponse


def audit(url: str) -> None:
    durations = []
    with httpx.Client(base_url=url, timeout=45) as client:
        health = client.get('/health').json()
        assert health['engine_mode'] == 'ml_production', health
        assert health['catalog_items'] == 1524, health
        count = 0
        for need, cluster, industry, level in product(
            ['route', 'quick_answer', 'tool', 'learn', None],
            get_args(Cluster), [None, *get_args(Industry)], get_args(Level),
        ):
            profile = dict(need=need, cluster=cluster, industry=industry, user_level=level)
            start = perf_counter()
            response = client.post('/api/recommendations', json=profile)
            durations.append((perf_counter() - start) * 1000)
            assert response.status_code == 200, (profile, response.text)
            result = response.json()
            schema = BrowseResponse if result['mode'] == 'browse' else RecommendationsResponse
            schema.model_validate(result)
            assert result['telemetry']['synthetic'] is False
            count += 1
        print(f'PASS {count} questionnaire/level combinations; HTTP p95={sorted(durations)[int(count*.95)]:.1f} ms', flush=True)
        for payload in [dict(need='bad'), dict(user_level='expert'), dict(is_skipped='true'),
                        dict(excluded_ids=['x']*201), dict(injected=True),
                        dict(cluster='money', first_click_item_id='unknown'),
                        dict(cluster='money', free_step_item_id='unknown')]:
            assert client.post('/api/recommendations', json=payload).status_code == 422, payload
        profile = dict(need='tool', cluster='money', industry='marketplace')
        result = client.post('/api/recommendations', json=profile).json()
        cards = result['block_1'] + result['block_2']
        ids = [c['item_id'] for c in cards]
        after = client.post('/api/recommendations', json={**profile, 'excluded_ids': ids}).json()
        assert not set(ids) & {c['item_id'] for c in after['block_1'] + after['block_2']}
        confirmed = client.post('/api/recommendations', json={**profile, 'free_step_item_id': ids[0]}).json()
        assert confirmed['block_2'][-1]['is_paid'], 'Seller must get a paid continuation'
        def request(_):
            r = client.post('/api/recommendations', json=profile)
            assert r.status_code == 200
            return [c['item_id'] for c in r.json()['block_1']]
        with ThreadPoolExecutor(max_workers=8) as executor:
            signatures = list(executor.map(request, range(32)))
        assert all(s == signatures[0] for s in signatures)
        print('PASS invalid input, exclusions, real paid continuation, 32 concurrent requests (8 workers)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    audit(parser.parse_args().url)
