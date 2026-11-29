"""Prepare unlabelled page-paragraph candidates for manual annotation, not an extraction service."""
import argparse
import csv
from pathlib import Path
import re

from member2_intelligence.dataset_validator import REQUIRED, validate_rows, grouped_split


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='Validate/split an existing clause CSV instead of preparing source candidates')
    parser.add_argument('--split', action='store_true')
    parser.add_argument('--holdout-lenders', action='store_true')
    parser.add_argument('--output',type=Path,default=Path('data/annotated/genuine_candidates.csv'))
    args = parser.parse_args()
    if args.input:
        with args.input.open(encoding='utf-8-sig',newline='') as f:
            rows = list(csv.DictReader(f))
        validate_rows(rows)
        if args.split:
            rows = grouped_split(rows, holdout_lenders=args.holdout_lenders)
    else:
        from pypdf import PdfReader
        rows = []
        with open('data/manifests/documents.csv',encoding='utf-8',newline='') as f:
            records = list(csv.DictReader(f))
        for record in records:
            if record['verification_status'] != 'verified_pdf_content':
                continue
            reader = PdfReader(record['local_file_location'])
            for page_no,page in enumerate(reader.pages,1):
                text = page.extract_text() or ''
                # Candidate boundaries only. Page joins/tables must be reviewed by annotators.
                chunks = re.split(r'\n\s*\n|\n(?=\s*\d+\.\d*\s)', text)
                for j,chunk in enumerate(chunks):
                    if len(chunk.strip()) < 40:
                        continue
                    rows.append(dict(document_id=record['document_id'], clause_id=f'{record["document_id"]}_P{page_no}_{j}',
                        lender=record['institution'],page_number=page_no,clause_text=chunk,
                        primary_label='',secondary_labels='[]',source_url=record['source_url'],
                        annotation_status='unannotated',data_origin='genuine',split=''))
        validate_rows(rows)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=REQUIRED);writer.writeheader();writer.writerows(rows)
    print(f'{len(rows)} rows; labels have not been assigned automatically')


if __name__ == '__main__':
    main()
