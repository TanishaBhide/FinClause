"""Verify public model metadata/configuration; optionally test real local inference.

Only public model identifiers are sent to Hugging Face. No agreement data is uploaded.
"""
import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from member2_intelligence import EngineConfig


def fetch(url: str) -> dict:
    with urlopen(url, timeout=60) as response:
        return json.load(response)


def verify(model_id: str, revision: str, expected_license: str, nli: bool) -> dict:
    metadata = fetch(f"https://huggingface.co/api/models/{model_id}/revision/{revision}")
    sha = metadata["sha"]
    config = fetch(f"https://huggingface.co/{model_id}/resolve/{sha}/config.json")
    license_name = metadata.get("cardData", {}).get("license")
    if license_name != expected_license:
        raise ValueError(f"Unexpected license for {model_id}: {license_name}")
    labels = {str(k): v.upper() for k, v in config.get("id2label", {}).items()}
    if nli and set(labels.values()) != {"ENTAILMENT", "NEUTRAL", "CONTRADICTION"}:
        raise ValueError(f"Unrecognized NLI labels: {labels}")
    return {"model_id": model_id, "revision": sha, "license": license_name,
            "model_type": config.get("model_type"), "id2label": labels,
            "config_verified": True, "weights_tested": False,
            "source_url": f"https://huggingface.co/{model_id}"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/config.yaml"))
    parser.add_argument("--output", type=Path, default=Path("data/manifests/models.json"))
    parser.add_argument("--smoke-inference", action="store_true",
                        help="Download weights and execute a synthetic CPU inference")
    args = parser.parse_args()
    config = EngineConfig.from_yaml(args.config)
    models = [verify(config.embedding_model, config.embedding_revision, "apache-2.0", False),
              verify(config.nli_model, config.nli_revision, "mit", True)]
    if args.smoke_inference:
        import torch
        from sentence_transformers import SentenceTransformer
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        encoder = SentenceTransformer(models[0]["model_id"], revision=models[0]["revision"],
                                      device="cpu", cache_folder=config.cache_dir)
        vector = encoder.encode(["A processing fee applies."], normalize_embeddings=True)
        assert vector.shape == (1, 384)
        models[0]["weights_tested"] = True
        models[0]["smoke_embedding_shape"] = list(vector.shape)
        del encoder
        tokenizer = AutoTokenizer.from_pretrained(models[1]["model_id"],
                      revision=models[1]["revision"], cache_dir=config.cache_dir)
        model = AutoModelForSequenceClassification.from_pretrained(models[1]["model_id"],
                      revision=models[1]["revision"], cache_dir=config.cache_dir).eval()
        tokens = tokenizer("A processing fee applies.", "There is a processing fee.", return_tensors="pt")
        with torch.inference_mode():
            probabilities = model(**tokens).logits.softmax(dim=-1)[0].tolist()
        mapping = {int(k): v.upper() for k, v in model.config.id2label.items()}
        assert set(mapping.values()) == {"ENTAILMENT", "NEUTRAL", "CONTRADICTION"}
        models[1]["weights_tested"] = True
        models[1]["smoke_probabilities"] = {mapping[i]: p for i, p in enumerate(probabilities)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"models": models,
        "purpose": "Availability and compatibility checks, not research evaluation"}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(models, indent=2))


if __name__ == "__main__":
    main()

