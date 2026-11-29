# Verified source and dataset status — 2026-11-25

The manifest records 11 downloaded, verified lender documents, including one scanned
IDFC agreement verified by viewing its title page (March 2026 v4). 10 PDFs have extractable text.
The collection includes a combined personal/business agreement and a loan booklet. Tata Capital's document is application terms;
do not count it as a full standalone agreement. Failed URLs and reasons are recorded, including
404s, certificate validation failures and a DNS failure. TLS verification was not bypassed.

Verified lenders: HDFC Bank, Axis Finance, Axis Bank, AU Small Finance Bank, Deutsche Bank India, Bandhan Bank, Tata Capital, IDFC FIRST Bank, Ujjivan Small Finance Bank, SMFG India Credit, Shinhan Bank India.

Use `data/manifests/documents.csv` for exact official source URLs, hashes, dates, page counts, versions,
local paths and verification status. Public availability is not a redistribution license. Keep raw
PDFs and derived text local until permission has been established. Collected files are not
independently annotated datasets. Source versions and boilerplate may overlap.

`genuine_candidates.csv` has 1103 unlabelled extracted
paragraph/page fragments. `genuine_pair_candidates.csv` has 749
unlabelled same-document candidate pairs. These require boundary/text review and human labels.
The IDFC scanned PDF contributes no text candidates; Person 1 OCR or manual transcription is needed.
Deutsche Bank has visibly garbled encoded characters in extracted text, requiring correction.

CUAD: downloaded official `data.zip`, SHA-256 recorded. Inspected 510 documents in CUADv1.json,
408 training documents and 102 test documents. Structure: data → paragraphs → context and qas →
question/id/answers/is_impossible. Supplemental review file contains 1,424 source answer spans in
liability, liquidated-damages and governing-law categories. No FinClause labels were assigned.
These categories have no automatic one-to-one mapping; each proposed use requires review.
Attribution: The Atticus Project, CUAD v1, CC BY 4.0, https://www.atticusprojectai.org/cuad/.

ContractNLI: downloaded official archive, inspected train/dev/test: 423/61/123 documents with 17
fixed hypotheses. Structure includes documents, text, character spans, annotation_sets and labels.
The downloaded license is CC BY 4.0; preserve attribution to Koreeda and Manning (2021) and
https://stanfordnlp.github.io/contract-nli/. Its original document/hypothesis task is evaluated
separately. No NDA pair is represented as an Indian loan contradiction example.

RBI KFS reference verified at https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12663&Mode=0.
It informs the choice to compare supplied disclosures, not automatic legal conclusions or training
examples. Genuine paired KFS evaluation has not been completed. Blank KFS templates inside a loan
agreement do not supply actual borrower disclosures.
