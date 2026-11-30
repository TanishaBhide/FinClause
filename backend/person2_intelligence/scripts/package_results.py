"""Package source, annotation candidates, smoke models and reports for local handoff.

Raw third-party documents, downloaded model weights, environments and Git internals
are omitted. Copyright restrictions on derived lender excerpts still apply.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile


def main() -> None:
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=root.parent/'FinClause_Implementation_Results.zip')
    args=parser.parse_args()
    excluded={'.git','.venv','.cache','.pytest_cache','__pycache__'}
    inventory=[]
    with zipfile.ZipFile(args.output,'w',zipfile.ZIP_DEFLATED) as archive:
        for directory,dirs,files in os.walk(root):
            dirs[:]=sorted(d for d in dirs if d not in excluded and not d.endswith('.egg-info')
                           and not (Path(directory).name=='data' and d=='raw'))
            for name in sorted(files):
                path=Path(directory)/name
                if path.resolve()==args.output.resolve():continue
                relative=(Path('FinClause')/path.relative_to(root)).as_posix()
                content=path.read_bytes()
                archive.writestr(relative,content)
                inventory.append({'path':relative,'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content)})
        archive.writestr('file_inventory.json',json.dumps(inventory,indent=2))
    with zipfile.ZipFile(args.output) as archive:
        if archive.testzip() is not None:raise RuntimeError('Archive integrity check failed')
    print(f'Verified {len(inventory)} files: {args.output}')


if __name__=='__main__':main()
