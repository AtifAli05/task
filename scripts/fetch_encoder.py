"""Fetch the pinned ONNX cross-encoder at image build time."""

import hashlib
import sys
from pathlib import Path
from urllib.request import urlopen

REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
BASE = f"https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/resolve/{REVISION}/"


def download(directory: Path):
    directory.mkdir(exist_ok=True, parents=True)
    for name, digest in [
        ("tokenizer.json", "688882a79f44442ddc1f60d70334a7ff5df0fb47"),
        ("onnx/model.onnx", "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a"),
    ]:
        with urlopen(BASE + name, timeout=120) as response:
            data = response.read()
        actual = (
            hashlib.sha256(data).hexdigest()
            if name.endswith("onnx")
            else hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        )
        if actual != digest:
            raise ValueError(f"Unexpected digest for {name}")
        (directory / Path(name).name).write_bytes(data)


if __name__ == "__main__":
    download(Path(sys.argv[1]))
