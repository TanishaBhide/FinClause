"""Distributable code/results package excluding lender excerpts and raw documents."""
import io,json,hashlib,zipfile,os
from pathlib import Path
import joblib


def main():
    root=Path(__file__).resolve().parents[1];target=root.parent/'FinClause_Person2_Final_Research.zip'
    inventory=[];omitted=[]
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        for directory,dirs,files in os.walk(root):
            dirs[:]=sorted(d for d in dirs if d not in {'.git','.venv','.cache','.pytest_cache','__pycache__'} and not d.endswith('.egg-info'))
            for name in sorted(files):
                path=Path(directory)/name;rel=path.relative_to(root);key=rel.as_posix()
                if key.startswith(('data/raw/','data/annotated/','data/review/','data/processed/')):
                    omitted.append(key);continue
                if key.startswith('data/research/') and path.suffix=='.csv':
                    omitted.append(key);continue
                if key.startswith('data/research/') and 'demo' in name:
                    omitted.append(key);continue
                if key.startswith('evaluation/reports/') and ('demo' in name or 'genuine_subset' in name or name.endswith('.log')):
                    omitted.append(key);continue
                content=path.read_bytes()
                if path.suffix=='.joblib':
                    obj=joblib.load(path)
                    training=obj.get('metadata',{}).pop('training_canonical_texts',[])
                    if training:
                        obj['metadata']['training_text_sha256s']=[hashlib.sha256(t.encode()).hexdigest() for t in training]
                        obj['metadata']['training_text_provenance_omitted_for_distribution']=True
                    buffer=io.BytesIO();joblib.dump(obj,buffer);content=buffer.getvalue()
                elif path.suffix=='.json' and key.startswith('models/'):
                    obj=json.loads(content);obj.pop('training_canonical_texts',None);content=json.dumps(obj,indent=2).encode()
                archive_name='FinClause/'+key;z.writestr(archive_name,content)
                inventory.append({'path':archive_name,'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content)})
        z.writestr('file_inventory.json',json.dumps(inventory,indent=2))
        z.writestr('LOCAL_DATA_NOTICE.txt','Raw lender PDFs, genuine lender excerpts, local annotation CSVs and text-bearing demos are excluded. They remain in the local workspace. Model copies have training-text provenance removed; they support inference, but research leakage checks require the original local artifacts and corpus. Original model artifacts are unchanged. Downloaded pretrained weights and environments are also excluded. Recreate data only where permitted; do not publish local lender excerpts without permission.\nOmitted local files:\n'+'\n'.join(omitted))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        assert not any('/data/raw/' in n or '/data/review/' in n for n in z.namelist())
        # Ensure distributed learned SVMs still deserialize and carry honest supervision.
        for name in ['tfidf','minilm']:
            saved=joblib.load(io.BytesIO(z.read(f'FinClause/models/weak/{name}_svm.joblib')))
            assert saved['metadata']['supervision']=='machine_weak'
            assert 'training_canonical_texts' not in saved['metadata']
    print(f'Verified {len(inventory)} files: {target}')


if __name__=='__main__':main()
