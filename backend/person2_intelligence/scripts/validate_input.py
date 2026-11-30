"""Validate Person 1 input without loading models or changing source content."""
import argparse
import json
import logging
from pathlib import Path

from member2_intelligence import DocumentInput, SchemaError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        document = DocumentInput.from_dict(json.loads(args.input.read_text(encoding="utf-8")))
    except (OSError, ValueError, SchemaError) as exc:
        logging.error("Input validation failed: %s", exc)
        return 2
    payload = document.to_dict()
    print(json.dumps({"document_id": document.document_id, "valid": True,
                      "total_clauses": len(payload["clauses"]),
                      "kfs_available": payload.get("kfs") is not None,
                      "analysis_performed": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

