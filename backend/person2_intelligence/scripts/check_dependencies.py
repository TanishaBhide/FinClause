"""Offline numerical/import smoke tests. Does not load pretrained weights."""
import json
from pathlib import Path


def main() -> None:
    import faiss
    import joblib
    import matplotlib
    import numpy as np
    import pandas as pd
    import sentence_transformers
    import torch
    from sklearn.svm import SVC
    from transformers import BertConfig, BertModel, DebertaV2Config, DebertaV2ForSequenceClassification

    matrix = np.eye(3, dtype="float32")
    index = faiss.IndexFlatIP(3)
    index.add(matrix)
    scores, indices = index.search(matrix, 1)
    assert indices[:, 0].tolist() == [0, 1, 2]
    assert np.allclose(scores, 1)
    svm = SVC(kernel="linear").fit([[0, 0], [0, 1], [2, 2], [2, 3]], [0, 0, 1, 1])
    assert svm.predict([[0, 0], [2, 2]]).tolist() == [0, 1]
    # Tiny random architectures check dispatch/runtime only; they are not pretrained models.
    with torch.inference_mode():
        bert = BertModel(BertConfig(vocab_size=32, hidden_size=16, num_hidden_layers=1,
                                   num_attention_heads=2, intermediate_size=32)).eval()
        assert bert(torch.tensor([[1, 2, 3]])).last_hidden_state.shape == (1, 3, 16)
        deberta = DebertaV2ForSequenceClassification(DebertaV2Config(vocab_size=32,
            hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
            intermediate_size=32, num_labels=3)).eval()
        assert deberta(torch.tensor([[1, 2, 3]])).logits.shape == (1, 3)
    result = {"faiss_inner_product": "passed", "svm_fit_predict": "passed",
              "bert_tiny_random_forward": "passed", "deberta_tiny_random_forward": "passed",
              "all_required_imports": "passed", "pretrained_weights_tested": False,
              "research_evaluation": False}
    path = Path("evaluation/reports/dependency_smoke.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
