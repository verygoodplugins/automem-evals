"""One-time public download. Live benchmark processes only load from this cache."""

import argparse
from pathlib import Path
from huggingface_hub import snapshot_download
from stack import REVISION

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    path = parser.parse_args().cache
    repo = "qdrant/bge-small-en-v1.5-onnx-q"
    snapshot_download(
        repo_id=repo,
        revision=REVISION,
        cache_dir=path,
        allow_patterns=[
            "config.json",
            "model_optimized.onnx",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
        ],
    )
    # FastEmbed resolves 'main' even when running offline. Use a dedicated cache.
    ref = path / "models--qdrant--bge-small-en-v1.5-onnx-q" / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    if ref.exists() and ref.read_text().strip() != REVISION:
        raise ValueError("use an empty lab cache")
    ref.write_text(REVISION)
