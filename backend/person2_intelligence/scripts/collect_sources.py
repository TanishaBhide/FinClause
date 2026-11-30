"""Reproducible public-source acquisition; raw lender documents are local-only."""
import csv
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
import zipfile
import ssl
import certifi
from datetime import datetime
from zoneinfo import ZoneInfo

SOURCES = [
 ('HDFC','HDFC Bank','Personal Loan Agreement','https://v.hdfc.bank.in/content/dam/hdfc-aem-microsites/common-pdfs/pdf/PL_Agreement.pdf',''),
 ('AXIS_FIN','Axis Finance','Personal Loan Agreement','https://www.axisfinance.in/docs/default-source/form-centre/agreement/personal-loan-agreement/pl-loan-agreement-english-v290325.pdf','v290325'),
 ('AXIS_BANK','Axis Bank','Agreement for Personal Power Loan','https://www.axisbank.com/docs/default-source/default-document-library/personal-loan-agreement-form.pdf?sfvrsn=2',''),
 ('YES','YES Bank','Personal Loan Terms and Conditions','https://www.yesbank.in/content/published/api/v1.1/assets/CONTDB4CF41B97B0418A99F91EB0B81E73FE/native/pl_agreement_version_aug24.pdf?channelToken=21f7ccfa2fc3401091938f541a6f8f2a&download=false','August 2024'),
 ('SBM','SBM Bank India','Personal Loan Agreement','https://www.sbm.bank.in/pdf/resources/Personal-Loan-Agreement.pdf','V2/2024'),
 ('AU','AU Small Finance Bank','Agreement for Personal Loan','https://www.au.bank.in/pdfs/au-forms/loan-agreements/personal-loan-agreement-personal-loan-agreementpdf.pdf',''),
 ('DEUTSCHE','Deutsche Bank India','Agreement for Personal Loan','https://www.deutsche.bank.in/dam/india/pdf/PL-Agreement-Feb22-V10.pdf','Feb22 V10'),
 ('BANDHAN','Bandhan Bank','Personal Loan Agreement','https://bandhan.bank.in/sites/default/files/2026-11/Personal-Loan-Agreement-10112026.pdf','10 November 2026 URL'),
 ('TATA','Tata Capital','Personal Loan Application Terms and Conditions','https://www.tatacapital.com/content/dam/tata-capital/pdf/tcfsl/PL_App_Form_TC.pdf',''),
 ('IDFC','IDFC FIRST Bank','Personal Loan Agreement Form','https://www.idfcfirst.bank.in/content/dam/idfcfirstbank/pdf/loans/Personal-Loan-Agreement-Form.pdf',''),
 ('INDUSIND','IndusInd Bank','Terms and Conditions of Personal Loan','https://www.indusind.bank.in/content/dam/indusind-corporate/Other/Terms_and_Conditions_Of_Personal_Loan_March-24-Versionnew.pdf','December 2023 printed; March 2024 URL'),
 ('SIB','South Indian Bank','OneScore Personal Loan Agreement','https://www.southindianbank.com/UserFiles/file/TandC_SIB_OneScore_Personal_Loan.pdf',''),
 ('UJJIVAN','Ujjivan Small Finance Bank','Personal Loan Agreement','https://www.ujjivansfb.bank.in/assets/request_f6e4944044.pdf',''),
 ('SMFG','SMFG India Credit','Personal Loan/Business Loan Agreement with KFS','https://assets.smfgindiacredit.com/sites/default/files/PL-BL-Agreement-with-KFS-English.pdf?VersionId=Ud1FfKTYTZNWhN8DZhTbbRKSBbXKMk3W','Version XXX February 2026'),
 ('SHINHAN','Shinhan Bank India','Personal Loan Booklet','https://shinhanbankindia.bank.in/assets/forms/forms-2024/Personal_Loan_Booklet_V1.pdf','V1'),
 ('RBL','RBL Bank','Personal Loan and Salary OD Agreement','https://webassets.rbl.bank.in/document/RETAIL%20LOANS/PIL%28Sal%29-SalOD-Loan-Agreement.pdf','May 2023'),
 ('BAJAJ','Bajaj Finance','Personal Loan Agreement','https://cms-assets.bajajfinserv.in/is/content/bajajfinance/salaried-personal-loan-agreement-2pdf?fmt=pdf&scl=1','public sample'),
 ('KOTAK_MITC','Kotak Mahindra Bank','Personal Loan Most Important Terms and Conditions','https://www.kotak.com/content/dam/Kotak/Customer-Service/Download-Forms/Personal-Banking/loans/personal_loan/pl-mitc-24oct.pdf','24oct URL'),
]


def download(url):
    with urlopen(Request(url, headers={'User-Agent': 'FinClause-academic-source-verification/1.0'}),
                 context=ssl.create_default_context(cafile=certifi.where()), timeout=30) as response:
        return response.read(), response.url


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--loans-only',action='store_true')
    parser.add_argument('--only',help='Comma-separated lender IDs; preserves other manifest records')
    args=parser.parse_args()
    from pypdf import PdfReader
    raw, manifests = Path('data/raw'), Path('data/manifests')
    raw.mkdir(parents=True, exist_ok=True)
    date = datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
    records = []
    old=manifests/'documents.csv'
    existing={}
    if old.exists():
        (manifests/'previous_document_attempts.csv').write_bytes(old.read_bytes())
        with old.open(encoding='utf-8',newline='') as f:existing={r['document_id']:r for r in csv.DictReader(f)}
    for did, lender, title, url, version in SOURCES:
        if args.only and did not in args.only.split(','):
            if did in existing:records.append(existing[did])
            continue
        record = dict(document_id=did, institution=lender, document_title=title, source_url=url,
            download_date='', document_type='personal_loan_terms' if did in {'TATA','INDUSIND'} else 'personal_loan_agreement',
            redistribution_status='No redistribution permission established; local research copy only',
            local_file_location='', document_version=version, verification_status='failed', sha256='', pages='', error='')
        if did=='SMFG':record['document_type']='personal_business_loan_agreement'
        if did=='SHINHAN':record['document_type']='personal_loan_booklet'
        if did=='RBL':record['document_type']='personal_loan_salary_overdraft_agreement'
        if did=='KOTAK_MITC':record['document_type']='personal_loan_mitc'
        try:
            content, final = download(url)
            if not content.startswith(b'%PDF'):
                raise ValueError('Not a PDF; HTML candidate needs separate content verification')
            reader = PdfReader(io.BytesIO(content))
            first = ' '.join((p.extract_text() or '') for p in reader.pages[:3])
            if not re.search(r'personal(?:\s*/\s*business)?\s+(?:power\s+)?loan', first, re.I):
                visual_path=manifests/'visual_verifications.json'
                visual=json.loads(visual_path.read_text()) if visual_path.exists() else {}
                verified=visual.get(did,{})
                if verified.get('sha256')!=hashlib.sha256(content).hexdigest():
                    raise ValueError('Content unverified; scanned documents need visual review')
                record['document_version']=verified['version']
            path = raw / f'{did}.pdf'
            path.write_bytes(content)
            record.update(download_date=date, local_file_location=path.as_posix(), verification_status='verified_pdf_content',
                          sha256=hashlib.sha256(content).hexdigest(), pages=len(reader.pages), final_url=final)
            if not first.strip():record.update(verification_status='verified_visual_scanned',error='OCR or manual transcription required')
        except Exception as exc:
            record['error'] = str(exc)
        records.append(record)
        print(did, record['verification_status'], flush=True)
    fields = list(dict.fromkeys(k for record in records for k in record))
    with (manifests/'documents.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(records)
    if args.loans_only or args.only:return
    support = []
    for name, url, license_name in [
        ('cuad','https://raw.githubusercontent.com/The-Atticus-Project/cuad/main/data.zip','CC BY 4.0'),
        ('contract_nli','https://stanfordnlp.github.io/contract-nli/resources/contract-nli.zip','See downloaded LICENSE')]:
        record = {'name':name,'url':url,'license':license_name,'download_date':date}
        try:
            content, final = download(url)
            (raw/f'{name}.zip').write_bytes(content)
            archive = zipfile.ZipFile(io.BytesIO(content))
            summaries = []
            for member in archive.namelist():
                if member.endswith('.json'):
                    obj = json.loads(archive.read(member))
                    summary = {'member':member,'keys':list(obj) if isinstance(obj,dict) else 'list'}
                    if isinstance(obj,dict) and 'documents' in obj:
                        summary.update(documents=len(obj['documents']),hypotheses=len(obj['labels']),
                                       document_keys=list(obj['documents'][0]),
                                       annotation_example=obj['documents'][0]['annotation_sets'][0])
                    if isinstance(obj,dict) and 'data' in obj:
                        summary.update(documents=len(obj['data']),document_keys=list(obj['data'][0]),
                                       paragraph_keys=list(obj['data'][0]['paragraphs'][0]),
                                       qa_keys=list(obj['data'][0]['paragraphs'][0]['qas'][0]))
                    summaries.append(summary)
            record.update(status='downloaded_and_schema_inspected',sha256=hashlib.sha256(content).hexdigest(),
                          bytes=len(content),members=archive.namelist(),schemas=summaries)
        except Exception as exc:
            record.update(status='failed',error=str(exc))
        support.append(record)
        print(name,record['status'],flush=True)
    (manifests/'supporting_datasets.json').write_text(json.dumps(support,indent=2),encoding='utf-8')
    for name,url in [('contract_nli_license','https://stanfordnlp.github.io/contract-nli/LICENSE'),
                     ('cuad_categories','https://raw.githubusercontent.com/The-Atticus-Project/cuad/main/category_descriptions.csv')]:
        try:
            content,_ = download(url)
            (manifests/(name+'.txt')).write_bytes(content)
        except Exception as exc:
            print(name, str(exc), flush=True)


if __name__ == '__main__':
    main()
