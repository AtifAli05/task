import asyncio
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=1)
def runtime(path):
    import openvino as ov
    from tokenizers import Tokenizer

    folder = Path(path) / "embedding"
    tokens = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokens.enable_truncation(max_length=256)
    model = ov.Core().compile_model(
        str(folder / "model_quantized.onnx"), "CPU", {"INFERENCE_NUM_THREADS": 2}
    )
    return tokens, model


class LocalEmbedder:
    def __init__(self, path):
        self.path = path

    def encode(self, text):
        tokenizer, model = runtime(self.path)
        t = tokenizer.encode(text)
        inputs = dict(
            input_ids=[t.ids], attention_mask=[t.attention_mask], token_type_ids=[t.type_ids]
        )
        values = {
            p.get_any_name(): np.array(inputs[p.get_any_name()], dtype=np.int64)
            for p in model.inputs
        }
        vector = model(values)[0][0].mean(axis=0)
        vector /= np.linalg.norm(vector)
        return np.pad(vector, (0, 1536 - vector.size)).tolist()

    async def aembed_query(self, text: str):
        return await asyncio.to_thread(self.encode, text)

    async def aembed_documents(self, texts: list[str]):
        return [await self.aembed_query(text) for text in texts]
