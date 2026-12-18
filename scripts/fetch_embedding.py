"""Verify and install the pinned local embedding model."""

import hashlib
import sys
from pathlib import Path
from urllib.request import urlopen

base = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/"
directory = Path(sys.argv[1]) / "embedding"
directory.mkdir(parents=True, exist_ok=True)
for filename, expected in [
    ("tokenizer.json", "c17ed520ed8438736732a54957a69306b8822215"),
    (
        "onnx/model_quantized.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
]:
    with urlopen(base + filename, timeout=120) as response:
        raw = response.read()
    actual = (
        hashlib.sha256(raw).hexdigest()
        if filename.endswith("onnx")
        else hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    )
    if actual != expected:
        raise ValueError("Unexpected embedding artifact")
    (directory / Path(filename).name).write_bytes(raw)
