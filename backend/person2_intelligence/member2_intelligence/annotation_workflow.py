"""Lossless quality triage and an explicit human-verification gate."""
import re
from collections import defaultdict
from .dataset_validator import canonical, validate_rows


def quality_issues(text: str) -> list[str]:
    words=text.split(); issues=[]
    if len(words)<12:issues.append('short_fragment')
    if len(words)>350:issues.append('compound_page_requires_segmentation')
    if '\ufffd' in text or re.search(r'\(cid:\d+\)|[\x00-\x08\x0b\x0e-\x1f]',text):
        issues.append('corrupt_extraction_verify_pdf')
    if re.search(r'_{5,}|\.{6,}',text) and len(words)<65:issues.append('unfilled_form')
    if text.rstrip().endswith((':',',','and','or')):issues.append('incomplete_boundary')
    if re.match(r'\s*(?:and|or|which|such|thereof|provided that)\b',text,re.I):issues.append('continuation_requires_context')
    if not re.search(r'\b(?:shall|may|must|will|is|are|agrees?|pay|paid|charges?|fees?|interest|repay|waiv|penalt|default|liab|notices?|govern|jurisdiction)\w*\b',text,re.I):
        issues.append('possibly_irrelevant_or_header')
    return issues


def clean_candidates(rows: list[dict]) -> tuple[list[dict],list[dict]]:
    validate_rows(rows)
    seen={}; clean=[]; quarantine=[]
    for row in rows:
        text=row['clause_text']; key=canonical(text); issues=quality_issues(text)
        duplicate=seen.get(key,'')
        if duplicate:issues.append('exact_duplicate')
        if not issues:seen[key]=row['clause_id']
        item={**row,'original_text':text,'quality_issues':';'.join(issues),'duplicate_of':duplicate}
        (quarantine if issues else clean).append(item)
    return clean,quarantine


def balanced_queue(rows: list[dict], limit: int) -> list[dict]:
    """Round-robin suggested class and lender; uncertainty sorts within each stratum."""
    buckets=defaultdict(list)
    for row in rows:buckets[(row['suggested_label'],row['lender'])].append(row)
    for values in buckets.values():values.sort(key=lambda r:(-float(r['review_priority']),r['clause_id']))
    selected=[]
    while len(selected)<limit and buckets:
        for key in sorted(list(buckets)):
            if len(selected)==limit:break
            selected.append(buckets[key].pop(0))
            if not buckets[key]:del buckets[key]
    return sorted(selected,key=lambda r:(-float(r['review_priority']),r['clause_id']))


def verified_export(reviewed: list[dict], originals: list[dict]) -> list[dict]:
    lookup={(r['document_id'],r['clause_id']):r for r in originals}; output=[]
    for row in reviewed:
        if row.get('review_status') not in {'human_verified','adjudicated'}:continue
        if not row.get('reviewer_id','').strip() or not row.get('verified_label','').strip():
            raise ValueError('Verified rows require reviewer identity and a verified label')
        key=(row['document_id'],row['clause_id'])
        if key not in lookup:raise ValueError('Unknown source identity')
        original=lookup[key]
        if any(row.get(k)!=original.get(k) for k in ['clause_text','page_number','source_url','lender']):
            raise ValueError('Source changed: create a separately versioned corrected candidate with provenance')
        output.append({**original,'primary_label':row['verified_label'],
            'secondary_labels':row.get('verified_secondary_labels') or '[]',
            'annotation_status':'adjudicated' if row['review_status']=='adjudicated' else 'human_annotated',
            'reviewer_id':row['reviewer_id'],'split':''})
    if not output:raise ValueError('No human-verified rows; machine suggestions cannot become training labels')
    validate_rows(output,training=True)
    return output
