"""Annotation validation and document/duplicate leakage checks."""
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache

from .schemas import Category

REQUIRED = ['document_id', 'clause_id', 'lender', 'page_number', 'clause_text',
            'primary_label', 'secondary_labels', 'source_url', 'annotation_status', 'data_origin', 'split']
VERIFIED = {'human_annotated', 'adjudicated'}


@lru_cache(maxsize=4096)
def canonical(text: str) -> str:
    return re.sub(r'\s+', ' ', text.casefold()).strip()


def near_duplicate(a: str, b: str, threshold: float=.92) -> bool:
    """Cheap upper bounds prune impossible matches without changing the ratio criterion."""
    matcher=SequenceMatcher(None,canonical(a),canonical(b))
    return matcher.real_quick_ratio()>=threshold and matcher.quick_ratio()>=threshold and matcher.ratio()>=threshold


def validate_rows(rows: list[dict], training: bool = False, allow_synthetic: bool = False, allow_weak: bool=False) -> None:
    seen, groups = set(), {}
    labels = {x.value for x in Category}
    for i, row in enumerate(rows):
        if set(REQUIRED) - row.keys():
            raise ValueError(f'Row {i}: missing columns {set(REQUIRED) - row.keys()}')
        key = (row['document_id'], row['clause_id'])
        if key in seen or not all(key) or not row['clause_text'].strip():
            raise ValueError(f'Row {i}: empty text/ID or duplicate identity')
        seen.add(key)
        if int(row['page_number']) < 1:
            raise ValueError(f'Row {i}: page_number must be positive')
        if row['primary_label'] and row['primary_label'] not in labels:
            raise ValueError(f'Row {i}: invalid label')
        secondary = json.loads(row['secondary_labels'] or '[]')
        if not isinstance(secondary, list) or any(x not in labels for x in secondary):
            raise ValueError(f'Row {i}: invalid secondary labels')
        if row['data_origin'] not in {'genuine', 'synthetic', 'modified'}:
            raise ValueError(f'Row {i}: invalid origin')
        if row['annotation_status'] not in VERIFIED | {'unannotated', 'needs_review', 'synthetic_fixture','machine_weak'}:
            raise ValueError(f'Row {i}: invalid annotation status')
        if row['split'] not in {'', 'train', 'validation', 'test'}:
            raise ValueError(f'Row {i}: invalid split')
        if training:
            synthetic = allow_synthetic and row['data_origin'] == 'synthetic' and row['annotation_status'] == 'synthetic_fixture'
            weak = allow_weak and row['data_origin']=='genuine' and row['annotation_status']=='machine_weak'
            if not row['primary_label'] or not (row['annotation_status'] in VERIFIED or synthetic or weak):
                raise ValueError('Training requires verified labels, or explicit synthetic smoke mode')
            if row['data_origin'] != 'genuine' and not allow_synthetic:
                raise ValueError('Non-genuine data requires explicit opt-in and separate reporting')
        previous = groups.setdefault(row['document_id'], row['split'])
        if previous != row['split']:
            raise ValueError('Document leakage across splits')
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if a['split'] and b['split'] and a['split'] != b['split']:
                if near_duplicate(a['clause_text'],b['clause_text']):
                    raise ValueError(f'Near-duplicate leakage: {a["clause_id"]} / {b["clause_id"]}')


def grouped_split(rows: list[dict], seed: int = 42, holdout_lenders: bool = False) -> list[dict]:
    """Union near-duplicate document groups before approximate 70/15/15 splitting."""
    import random
    rows = [dict(row) for row in rows]
    docs = sorted({r['document_id'] for r in rows})
    parent = {d: d for d in docs}
    def find(d):
        while parent[d] != d:
            parent[d] = parent[parent[d]]
            d = parent[d]
        return d
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if a['document_id'] != b['document_id'] and (
                (holdout_lenders and a['lender'] == b['lender']) or
                near_duplicate(a['clause_text'],b['clause_text'])):
                parent[find(a['document_id'])] = find(b['document_id'])
    clusters = sorted({find(d) for d in docs})
    if len(clusters) < 3:
        raise ValueError('At least three independent document/duplicate clusters are needed; annotate more documents')
    random.Random(seed).shuffle(clusters)
    n_test = max(1, round(len(clusters) * .15))
    n_val = max(1, round(len(clusters) * .15))
    assignment = {d: ('test' if i < n_test else 'validation' if i < n_test + n_val else 'train')
                  for i, d in enumerate(clusters)}
    for row in rows:
        row['split'] = assignment[find(row['document_id'])]
    validate_rows(rows)
    return rows
