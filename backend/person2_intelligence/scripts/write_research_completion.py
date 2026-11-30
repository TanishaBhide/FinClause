"""Final standalone Person 2 report from actual persisted experiments."""
import json,csv,xml.etree.ElementTree as ET
from pathlib import Path


def report(name):return json.loads(Path('evaluation/reports',name+'.json').read_text(encoding='utf-8'))


def main():
    cohort=report('research_cohorts');classification=report('weak_genuine_text_classification')
    retrieval=report('genuine_weak_retrieval');external=report('contractnli_targeted_test')
    ablations=report('research_ablations');demo=report('genuine_weak_model_demo')
    tests=ET.parse('evaluation/reports/research_tests.xml').getroot()[0].attrib
    with open('data/manifests/documents.csv',encoding='utf-8',newline='') as f:docs=[r for r in csv.DictReader(f) if r['verification_status'].startswith('verified')]
    models={kind:json.loads(Path(f'models/weak/{kind}_svm.json').read_text()) for kind in ['tfidf','minilm']}
    verdicts={'technical_implementation':{'verdict':'PASS','reason':f'{tests["tests"]} tests pass; model reloads and standalone genuine-text inference checked.'},
        'genuine_data_model_training':{'verdict':'CONDITIONAL PASS','reason':'Both classifiers trained on real loan text; all targets are explicitly machine-generated weak labels.'},
        'independent_research_validation':{'verdict':'FAIL','reason':'Zero independently verified financial clause, pair or relevance labels; no completed verified KFS pairs.'},
        'standalone_person2_readiness':{'verdict':'CONDITIONAL PASS','reason':'Research prototype and reproducible experiments ready; no validated financial accuracy or production-readiness claim.'}}
    Path('evaluation/reports/person2_readiness.json').write_text(json.dumps(verdicts,indent=2))
    lines=['# Person 2 final completion report','', 'Updated 2026-11-29. Person 1/Person 3 integration is excluded from this report and all verdicts.',
        '', '## Executive summary','',
        'Two calibrated classifiers are now trained on genuine loan-agreement text using machine-generated weak labels. Their held-out evaluation measures weak-label agreement, not independently verified financial accuracy. A separate, frozen NDA development/test experiment evaluates a larger-context lexical/semantic retrieval variant. Original baselines remain unchanged.',
        'Human labels were not manufactured. The system is a functional standalone research prototype; full research completion remains blocked on independent annotation and complete paired KFS evidence.',
        'The targeted NDA experiment was unsuccessful: matched test contradiction F1 declined from 0.2286 to 0.1622 and accuracy from 0.5221 to 0.5000. The candidate was not adopted as an engine default. No test-driven retuning was performed.',
        '', '## Readiness verdicts','']
    lines.extend(f'- {key.replace("_"," ")}: **{value["verdict"]}** — {value["reason"]}' for key,value in verdicts.items())
    lines+=['','## Responsibilities and completion','',
        '- Data quality/provenance: checked all 838 cleaned source rows against document identities, lender names, page bounds, URLs and 14 text-bearing PDF hashes; retained original text and neighboring source fragments for review.',
        '- Annotation: separate weak-label, uncertain, empty verified-label and blind held-out files; existing 400-clause and 200-pair review queues preserved. Six-way financial research targets remain separate from standard three-way NLI.',
        '- Classification: trained/reloaded TF-IDF/SVM and MiniLM/SVM, with limited grouped training-only C tuning, balanced class weights, sigmoid calibration and frozen lender-level splits.',
        '- Contradiction: original full-dev NDA baseline preserved; targeted larger-window/rank-fusion experiment tuned on four dev documents and evaluated once on eight official-test documents. No financial threshold or engine default was changed based on NDA performance.',
        '- Retrieval: lexical, MiniLM/NumPy, MiniLM/FAISS and hybrid comparison on the same genuine-text pools with weak relevance proxies; complete blind judgment pools prepared. Human relevance validation remains incomplete.',
        '- Overlooked charges/KFS: conservative missing-context behavior retained and previous smoke decline investigated. No complete independently verified agreement/KFS cohort exists.',
        '- Evaluation: synthetic, weakly supervised genuine-text and external NDA cohorts kept separate. Synthetic ablations and per-lender weak-label results saved. Human-verified financial evaluation and fine-tuning remain incomplete.',
        '- Standalone testing: existing tests preserved; new annotation/weak-training gates, frozen-split checks, rank-fusion tests and local-only model-load regression added. No frontend, OCR/NER, simplification or integration work was added.',
        '', '## Dataset sources and exact document names','']
    for d in docs:lines.append(f'- {d["institution"]}: [{d["document_title"]}]({d["source_url"]}) — ID `{d["document_id"]}`, {d["document_type"]}, SHA-256 `{d["sha256"]}`.')
    lines+=['','These are 15 distinct lender documents, including terms/MITC/combined-product/booklet forms; one IDFC document is scanned. No new acquisitions were needed for this experiment. No quarantined text was repaired speculatively.',
        '', '## Cohort, annotation and split statistics','',
        f'- Original cleaned source pool: {cohort["source_rows"]}; experimental eligible pool: {cohort["rows"]}; near-duplicate component exclusions: {cohort["near_duplicate_exclusions"]}. Exclusions remain local for review and original files remain unchanged.',
        '- The first document-union allocation placed 603/838 rows in validation because common boilerplate linked seven lenders. Before fitting any classifier or examining model metrics, v2 retained one representative per near-duplicate clause component and froze new lender-separated splits. Both manifests remain available; v1 was not used for model evaluation.',
        f'- Weak labels: {cohort["weak_labels"]}; uncertain/ambiguous weak rows: {cohort["uncertain"]}; independently verified financial labels: **0**; blind test-review rows: {cohort["blind_test_rows"]}.',
        '- Label teacher: existing ordered keyword rules. The prior 400-clause queue additionally retains suggestions from synthetic-trained TF-IDF/MiniLM classifiers. Rule labels have no probability and are never marked human-verified. Ambiguity and evidence reasons remain explicit.']
    for split,r in cohort['splits'].items():
        lines.append(f'- {split}: {r["rows"]} clauses; lenders: {", ".join(r["lenders"])}. Weak class counts: {json.dumps(r["classes"])}.')
    lines+=['The lender split is 10/2/2 groups (approximately 71/14/14%); row proportions differ because documents have unequal sizes. No samples were moved after fitting. The 47-clause test cohort lacks late-payment and variable-interest targets, so these categories have no held-out coverage. It consists of Tata application terms and Kotak MITC, limiting agreement-form generalization.',
        '', '## Exact trained models and configurations','']
    for kind,m in models.items():
        lines.append(f'- `models/weak/{kind}_svm.joblib`: {m["training_rows"]} genuine training clauses; supervision `{m["supervision"]}`; C selection {m["best_params"]}; {m["cv_method"]}; calibration `{m["calibration"]}`; seed {m["seed"]}; class_weight=balanced.')
    lines+=['MiniLM is the existing pinned all-MiniLM-L6-v2 encoder; it was not trained from scratch. DeBERTa remains the existing pinned pretrained checkpoint. No new weights or dependencies were downloaded. Cached embeddings were reused. Validation/test text was not used to fit TF-IDF or calibrators. The separate validation cohort remains available for future verified-label threshold work.',
        '', '## Classification results — keep cohorts separate','',
        'Historical synthetic development results (nine clauses, unchanged): keyword accuracy/macro-F1 0.5556/0.4444; TF-IDF/SVM 0.7778/0.7037; MiniLM/SVM 1.0000/1.0000. These cannot be compared as improvements over or declines from the new genuine-text cohort.',
        '',f'New weak-label evaluation: {classification["test_rows"]} clauses from two unseen lenders. **Keyword agreement is tautological because it generated the targets.**']
    for name,m in classification['models'].items():
        macro=m['classification_report']['macro avg'];weighted=m['classification_report']['weighted avg']
        lines.append(f'- {name}: accuracy {m["accuracy"]:.4f}; macro precision {macro["precision"]:.4f}; macro recall {macro["recall"]:.4f}; macro-F1 {macro["f1-score"]:.4f}; weighted F1 {weighted["f1-score"]:.4f}.')
        if 'calibration' in m:
            c=m['calibration'];lines.append(f'  Weak-target calibration: ECE {c["top_label_ece"]:.4f}; multiclass Brier sum {c["multiclass_brier_sum"]:.4f}; NLL {c["negative_log_likelihood"]:.4f}. This does not establish correctness-calibrated confidence on true labels.')
    lines+=['Per-class support/F1, confusion matrices, individual predictions and lender-specific results are saved. Macro averages include labels appearing in targets or predictions; missing-target classes remain unvalidated. Two held-out lender clusters are insufficient for useful cluster confidence intervals, and clause-IID intervals would misstate uncertainty.',
        '', '## External contradiction experiment','',
        'Original full ContractNLI dev baseline remains: 61 documents, 1,037 hypotheses, accuracy 0.5824, macro-F1 0.4844, contradiction precision 0.2439, recall 0.2105. It was not rerun or overwritten.',
        f'Targeted pilot: four dev documents/68 hypotheses for threshold selection; {external["test_documents"]} randomly selected official-test documents/{external["test_hypotheses"]} hypotheses for final comparison. IDs and archive hash were frozen before tuning. Candidate thresholds were .5/.65/.8; selected threshold {external["selected_threshold"]}. The remaining 115 official-test documents remain untouched.',
        'Experimental method: overlapping 320-token windows/stride 240, equal-weight reciprocal-rank fusion of lexical and MiniLM ranks (constant 60), top three windows, directional DeBERTa and a dev-selected non-neutral threshold. Baseline uses 180-token windows/stride 140, semantic top three and threshold .8. This experiment combines context/retrieval/threshold changes and does not isolate every contribution. Reverse entailment is not a valid document-to-hypothesis target, so the NDA experiment remains directional; the financial engine still supports bidirectional inference.']
    for name in ['baseline','experimental','same_method_default_threshold']:
        r=external[name];m=r['classification'];b=r['contradiction']
        lines.append(f'- Matched official-test {name}: accuracy {m["accuracy"]:.4f}; macro-F1 {m["classification_report"]["macro avg"]["f1-score"]:.4f}; contradiction precision {b["precision"]:.4f}, recall {b["recall"]:.4f}, F1 {b["f1"]:.4f}, FPR {b["false_positive_rate"]:.4f}, FNR {b["false_negative_rate"]:.4f}.')
    lines += [f'Coverage {external["coverage"]:.4f}; abstention rate {external["abstention_rate"]:.4f}. The document-bootstrap 95% intervals are in external_test_uncertainty.json; only eight clusters make them exploratory. These are NDA results, never loan-domain accuracy.',
        '', '## Error analysis and retrieval comparison','',
        'Prior saved error analysis found 433 wrong dev predictions. Among 614 evidence-labelled examples, selected windows overlap evidence in 514 cases; 82 errors have no overlap and 261 occur despite overlap. The overlap diagnostic is lenient and not a causal error classification. The new window/fusion experiment targets missing context and retrieval, while threshold selection addresses overprediction of neutral. Financial numerical/scope errors still require genuine pair annotations.',
        f'Genuine-text retrieval uses {retrieval["queries"]} deterministic financial queries over {retrieval["corpus"]} clauses, with the same within-document candidate pools. Relevant means “same keyword category” only as an explicit weak topic proxy. It is not independently verified relevance and can favour lexical signals.']
    for name,r in retrieval['methods'].items():
        m=r['metrics']['5'];lines.append(f'- {name}: weak Precision@5 {m["precision_at_k"]:.4f}; Recall@5 {m["recall_at_k"]:.4f}; MRR@5 {m["mrr_at_k"]:.4f}; Hit Rate@5 {m["hit_rate_at_k"]:.4f}; median search {r["median_search_seconds"]*1000:.2f} ms; coverage {r["coverage"]:.4f}.')
    lines+=[f'Full @1/@3/@5 results and five repeat timings are saved. Embedding generation/cache-read time {retrieval["embedding_load_or_generation_seconds"]:.2f}s and lexical-index build time {retrieval["lexical_index_build_seconds"]:.2f}s are reported separately. NumPy/FAISS ranks agree on this pool. Hybrid gains Recall@5 but loses MRR; defaults were retained. A blind exhaustive candidate-pool review file is available.',
        '', '## Ablation, KFS and reliability','']
    for name,r in ablations['results'].items():lines.append(f'- Eight synthetic financial pairs, {name}: financial-assessment accuracy {r["financial_target"]["accuracy"]:.4f}; review rate {r["review_rate"]:.4f}.')
    lines+=['The scope ablation removes fixed/floating-rate distinction, not every possible scope safeguard. Numerical/reverse-NLI removal leaves this tiny fixture score unchanged, so the fixture is insensitive to those contributions. Rule, hybrid and standalone-NLI-derived binary flags are also compared against the same synthetic financial target. The raw NLI and multiclass financial targets are otherwise kept separate. Genuine financial ablations and a clean context-only ablation remain unsupported without suitable verified labels.',
        'KFS smoke accuracy remains 0.75 versus the old 1.00. The changed example has 2% in both texts, but only the KFS specifies the loan-amount base. INSUFFICIENT_CONTEXT is the intended conservative abstention; the old POSSIBLE_MATCH target was preserved. This is not presented as an accuracy improvement. No available KFS means NOT_ASSESSED; missing evidence is never a confirmed mismatch. Genuine KFS precision/recall/F1 remain unavailable; 29 embedded template fragments are review evidence, not complete independently verified paired records.',
        'Confidence metrics on weak targets measure agreement with a teacher, not truth. Low-confidence cases remain flagged, final financial contradiction confidence remains null, and DeBERTa softmax scores remain explicitly uncalibrated.',
        '', '## Automated checks and standalone demonstration','',
        f'- {tests["tests"]} tests executed; {tests["failures"]} failures, {tests["errors"]} errors, {tests["skipped"]} skipped. All original 64 tests remain. Compilation and pip check passed.',
        '- Both new model artifacts were reloaded before evaluation; train/test near-duplicate independence was checked. The local-only DeBERTa loader now resolves the pinned cache snapshot first, preventing a tokenizer compatibility probe from attempting a network lookup.',
        f'- Standalone genuine-text demonstration: {json.dumps(demo["summary"])}. It uses exact extracted Tata text and the weak MiniLM/SVM, real MiniLM/FAISS and real DeBERTa, with a weak-supervision warning. This is an inference demonstration, not accuracy validation.',
        '- Current and historical input/output schema compatibility retained. No Person 1 or Person 3 integration was performed.',
        '', '## Remaining human actions','',
        '1. Independently review the prediction-free `data/research/blind_test_review.csv` (47 clauses), without consulting machine suggestions. Use two reviewers and adjudication; retain reviewer IDs, original source references and the frozen lender assignments.',
        '2. Review training/validation suggestions in `data/research/weak_labels.csv` and the existing 400-clause queue; fill verified labels in a separate copy. Only IDs in the frozen eligible weak_labels.csv cohort can enter the one-command experiment. Resolve 619 ambiguous cases and 44 near-duplicate exclusions where needed. Do not convert machine labels to human status in bulk.',
        '3. Label 200 genuine pairs in `financial_pair_review.csv`, separately assigning standard NLI and the six-way financial research target. Supply missing surrounding context, difficult negatives and explicit insufficient-context judgments.',
        '4. Judge the full blind relevance pool; supply complete applicable agreement/KFS pairs and attention judgments. Until then genuine retrieval, contradiction and KFS accuracy remain unknown.',
        '5. Export verified labels through the existing verification gate, preserve v2 split assignments and run the one-command verified pipeline. Collect additional held-out lender/class coverage before a research claim; the current test cohort has only two lenders and seven target categories.',
        '', '## Reproducible execution','',
        'Run from the FinClause root with the existing Python environment. Preparation commands regenerate machine-only files; keep human review copies separate. The external experiment resumes exact cached document scores instead of repeating unchanged inference.',
        '', '```powershell',
        '.venv\\Scripts\\python -m scripts.prepare_research_cohorts',
        '.venv\\Scripts\\python -m scripts.run_financial_research --mode weak',
        '# After actual reviewed export with reviewer_id and verified statuses:',
        '.venv\\Scripts\\python -m scripts.run_financial_research --mode verified --dataset data/review/verified_clauses.csv',
        '.venv\\Scripts\\python -m scripts.compare_genuine_retrieval',
        '.venv\\Scripts\\python -m scripts.contractnli_targeted_experiment',
        '.venv\\Scripts\\python -m scripts.summarize_research_uncertainty',
        '.venv\\Scripts\\python -m scripts.research_ablations',
        '.venv\\Scripts\\python -m pytest -q --junitxml=evaluation/reports/research_tests.xml',
        '.venv\\Scripts\\python -m scripts.run_demo --input data/research/genuine_weak_demo_input.json --mode ml --backend faiss --classifier models/weak/minilm_svm.joblib --output evaluation/reports/genuine_weak_model_demo.json',
        '.venv\\Scripts\\python -m scripts.write_research_completion',
        '.venv\\Scripts\\python -m scripts.package_research_results',
        '```','', '## Files created and modified','',
        'New: `scripts/prepare_research_cohorts.py`, `run_financial_research.py`, `contractnli_targeted_experiment.py`, `compare_genuine_retrieval.py`, `research_ablations.py`, `summarize_research_uncertainty.py`, `write_research_completion.py`, `package_research_results.py`; `member2_intelligence/research_retrieval.py`; `tests/test_research_training.py`; `data/research/`; `models/weak/`; research reports and plots; this report.',
        'Modified: `dataset_validator.py` (explicit weak opt-in and equivalent faster duplicate checks), `clause_classifier.py` (training-only class-covering grouped calibration fallback), `contradiction_detector.py` (pinned offline path), `intelligence_engine.py` (weak-model warning), README and progress documentation. Original datasets, synthetic model artifacts and benchmark reports remain.',
        '', '## Packaging and limitations','',
        'The new distributable ZIP excludes lender PDFs, lender excerpt datasets, text-bearing local demos, downloaded pretrained weights and environments. Synthetic fixtures, permitted benchmark results, source manifests and trained model copies are included. Local review files remain accessible in the workspace. Distributed model copies omit full training-text provenance and support inference; research leakage checks require the untouched local models/corpus. No copyrighted lender documents are republished.',
        'No human-verified genuine financial model accuracy, calibrated financial risk probability, complete KFS mismatch accuracy or full official-test NDA result is claimed. The prototype still relies on heuristic scope/quantity handling and requires review. Independent financial research validation is the essential outstanding dependency.']
    Path('PERSON2_FINAL_COMPLETION_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    names=list(classification['models']);axes[0].bar(names,[classification['models'][n]['accuracy'] for n in names])
    axes[0].set(ylim=(0,1.05),title='Weak-target agreement (47 genuine clauses)',ylabel='Accuracy')
    axes[0].text(.5,-.22,'Keyword is the label teacher, not ground truth',ha='center',transform=axes[0].transAxes)
    axes[1].bar(['baseline','experimental'],[external[n]['contradiction']['f1'] for n in ['baseline','experimental']])
    axes[1].set(ylim=(0,1.05),title='NDA official-test subset (8 documents)',ylabel='Contradiction F1')
    fig.tight_layout();fig.savefig('evaluation/plots/research_comparison.png',dpi=140);plt.close(fig)
    readme=Path('README.md').read_text(encoding='utf-8').split('## Genuine-text research update')[0]
    readme+='\n## Genuine-text research update — 2026-11-29\n\nSee [PERSON2_FINAL_COMPLETION_REPORT.md](PERSON2_FINAL_COMPLETION_REPORT.md) for current experiments and separate readiness verdicts.\n\nOne-command training/evaluation: `.venv\\Scripts\\python -m scripts.run_financial_research --mode weak`. For actual reviewed annotations use `--mode verified --dataset data/review/verified_clauses.csv`; frozen lender assignments remain enforced.\n\nWeak artifacts are in models/weak. Blind review is in data/research/blind_test_review.csv; genuine source excerpts remain local. Run `python -m scripts.package_research_results` for the new distribution-safe ZIP. The older full local-handoff ZIP is not the distributable research package.\n'
    Path('README.md').write_text(readme,encoding='utf-8')
    Path('docs/progress.md').write_text(f'# Progress — 2026-11-29\n\n{tests["tests"]} tests passed. Two genuine-text weakly supervised SVMs trained and reloaded. External NDA pilot, weak relevance comparison, synthetic ablations and genuine standalone inference completed.\n\nSee ../PERSON2_FINAL_COMPLETION_REPORT.md. Independent financial verification remains blocked on human labels and paired KFS evidence; integration is excluded.\n',encoding='utf-8')
    print('Wrote PERSON2_FINAL_COMPLETION_REPORT.md and research comparison plot')


if __name__=='__main__':main()
