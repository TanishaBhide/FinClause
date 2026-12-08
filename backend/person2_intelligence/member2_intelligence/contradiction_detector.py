"""Pinned, local DeBERTa pair inference with actual config-derived label mapping."""
import os

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from .config import EngineConfig


class NLIPredictor:
    def __init__(self, config: EngineConfig) -> None:
        self.config = config
        self.device = ('cuda' if torch.cuda.is_available() else 'cpu') if config.device == 'auto' else config.device
        if self.device == 'cpu':
            # PyTorch defaults to physical cores only; FINCLAUSE_TORCH_THREADS overrides.
            torch.set_num_threads(max(1, int(os.environ.get('FINCLAUSE_TORCH_THREADS', os.cpu_count() or 1))))
        kwargs = dict(revision=config.nli_revision, cache_dir=config.cache_dir, local_files_only=config.local_files_only)
        model_path=config.nli_model
        if config.local_files_only:
            from huggingface_hub import snapshot_download
            # Resolve a pinned cached path first: tokenizer compatibility probes in
            # some Transformers versions otherwise contact the Hub despite local_files_only.
            model_path=snapshot_download(config.nli_model,revision=config.nli_revision,cache_dir=config.cache_dir,local_files_only=True)
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, **kwargs)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_path, **kwargs).to(self.device).eval()
        self.labels = {int(k): v.upper() for k, v in self.model.config.id2label.items()}
        if set(self.labels.values()) != {'ENTAILMENT', 'NEUTRAL', 'CONTRADICTION'}:
            raise ValueError('Checkpoint has an unsupported NLI label mapping')

    def predict_pairs(self, pairs: list[tuple[str, str]]) -> list[dict | None]:
        """Overlength pairs abstain instead of silently discarding contractual exceptions."""
        output = [None]*len(pairs)
        limit = min(512, self.model.config.max_position_embeddings)
        valid=[]
        for i,(a,b) in enumerate(pairs):
            tokens=self.tokenizer(a,b,truncation=False)
            if len(tokens['input_ids'])<=limit:valid.append((i,tokens))
        # Similar lengths in the same batch = far less padding computed on CPU. Results are written
        # back by original position, so output order and values are unchanged.
        valid.sort(key=lambda item: len(item[1]['input_ids']))
        for start in range(0,len(valid),self.config.batch_size):
            batch=valid[start:start+self.config.batch_size]
            tokens=self.tokenizer.pad([t for _,t in batch],padding=True,return_tensors='pt')
            tokens={k:v.to(self.device) for k,v in tokens.items()}
            with torch.inference_mode():
                values = self.model(**tokens).logits.softmax(-1).cpu().tolist()
            for (position,_),scores in zip(batch,values):
                probs = {self.labels[i]: float(p) for i,p in enumerate(scores)}
                output[position]={'label':max(probs,key=probs.get),'probabilities':probs}
        return output
