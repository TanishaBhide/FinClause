"""Record actual installed versions and CPU/GPU availability, not assumptions."""
import argparse
import importlib.metadata
import json
import os
import platform
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    packages = ["sentence-transformers", "transformers", "torch", "scikit-learn",
                "faiss-cpu", "numpy", "pandas", "joblib", "matplotlib", "PyYAML", "pytest"]
    versions = {}
    for name in packages:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    result = {"python": platform.python_version(), "platform": platform.platform(),
              "cpu_count": os.cpu_count(), "versions": versions,
              "supported_python": platform.python_version_tuple()[:2] in [("3", "10"), ("3", "11")]}
    try:
        import torch
        result["cuda_available"] = torch.cuda.is_available()
        result["gpu_name"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except (ImportError, OSError) as exc:
        result["torch_error"] = str(exc)
    encoded = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
