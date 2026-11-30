"""Meaningful boundary tests using synthetic fixtures, never research labels."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from member2_intelligence import DocumentInput, EngineConfig, SchemaError

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def document():
    return json.loads((ROOT / "data/samples/mock_agreement.json").read_text(encoding="utf-8"))


def test_lossless_roundtrip_and_no_input_mutation(document):
    original = copy.deepcopy(document)
    parsed = DocumentInput.from_dict(document)
    document["clauses"][0]["text"] = "changed"
    assert parsed.to_dict() == original
    exported = parsed.to_dict()
    exported["clauses"][0]["source_location"]["bbox"][0] = -999
    assert parsed.to_dict() == original


@pytest.mark.parametrize("page", [0, -1, True, 2.5, "2", None])
def test_invalid_pages(document, page):
    document["clauses"][0]["page_number"] = page
    with pytest.raises(SchemaError, match="page_number"):
        DocumentInput.from_dict(document)


@pytest.mark.parametrize("field", ["document_id", "clauses"])
def test_missing_required_document_field(document, field):
    del document[field]
    with pytest.raises(SchemaError):
        DocumentInput.from_dict(document)


def test_duplicate_clause_ids(document):
    document["clauses"].append(copy.deepcopy(document["clauses"][0]))
    with pytest.raises(SchemaError, match="duplicate ID"):
        DocumentInput.from_dict(document)


def test_empty_document_is_valid():
    assert DocumentInput.from_dict({"document_id": "EMPTY", "clauses": []}).document_id == "EMPTY"


def test_optional_fields_can_be_omitted():
    value = {"document_id": "D", "clauses": [{"clause_id": "C", "text": "  No fee.  ", "page_number": 1}]}
    assert DocumentInput.from_dict(value).to_dict() == value


def test_kfs_association(document):
    document["kfs"] = {"document_id": "K", "associated_document_id": "unrelated", "clauses": []}
    with pytest.raises(SchemaError, match="associated_document_id"):
        DocumentInput.from_dict(document)
    document["kfs"]["associated_document_id"] = document["document_id"]
    assert DocumentInput.from_dict(document).to_dict() == document


def test_nonfinite_metadata_rejected(document):
    document["clauses"][0]["entities"][0]["normalized_value"] = float("nan")
    with pytest.raises(SchemaError, match="finite JSON"):
        DocumentInput.from_dict(document)


def test_invalid_entity(document):
    document["clauses"][0]["entities"] = [{"value": "2%"}]
    with pytest.raises(SchemaError, match="type"):
        DocumentInput.from_dict(document)


def test_config_load():
    assert EngineConfig.from_yaml(ROOT / "configs/config.yaml").device == "cpu"


@pytest.mark.parametrize("kwargs", [{"top_k": 0}, {"seed": True}, {"device": "magic"},
    {"low_confidence_threshold": 2}, {"similarity_threshold": float("nan")},
    {"batch_size": True}, {"local_files_only": "false"}])
def test_config_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        EngineConfig(**kwargs)


def test_config_rejects_typos(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("topk: 5", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown"):
        EngineConfig.from_yaml(path)


def test_all_mock_inputs_validate():
    for path in (ROOT / "data/samples").glob("mock*.json"):
        DocumentInput.from_dict(json.loads(path.read_text(encoding="utf-8")))


def test_validation_cli_does_not_claim_analysis():
    result = subprocess.run([sys.executable, "-m", "scripts.validate_input",
                             "data/samples/mock_with_kfs.json"], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    output = json.loads(result.stdout)
    assert output["valid"] is True
    assert output["kfs_available"] is True
    assert output["analysis_performed"] is False


def test_invalid_cli_exits_nonzero(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"document_id": "D"}', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "scripts.validate_input", str(path)],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2
    assert "clauses" in result.stderr
