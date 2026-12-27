"""Small pinned generative reader. Receives only a query and ordered visible texts."""

import hashlib
import re
from collections import Counter

REVISIONS = {
    "large": "0be7ba1a4e2eb0bc218944cfac36fd405ed94eb6",
    "small": "311454e83bc784267fd7eef5940ee854144abbec",
    "base": "c6a1b98a4a35e1063d88edaceef4dc52cf3b2784",
}
SMALL = {
    "tokenizer.json": "d7af4599a1914d04aaf44839418757f40ccca4c78033edeba369484978378335",
    "encoder_model_quantized.onnx": "968ce399b8dcdfd4c36833db51e9f78f327f7272ee9e2777fc2b3c8693208e90",
    "decoder_model_merged_quantized.onnx": "73e2e942503221d7844715a8d824f68d8a2e878483f1c923849c177f0c441df1",
}
BASE = {
    "tokenizer.json": SMALL["tokenizer.json"],
    "encoder_model_quantized.onnx": "ea3f6bf594f5e4133311a59d54d3471ae2440bbe613bca398248c2bd32a5b6ec",
    "decoder_model_merged_quantized.onnx": "92efb296407104c5723ff0719fbcee97eb980b4e9e9b6d04fba7ef35f67f408c",
}
LARGE = {
    "tokenizer.json": SMALL["tokenizer.json"],
    "encoder_model_quantized.onnx": "07f837c143f42a4f6b0d97010a9be1588167ce2272215475164cd457b2c461a6",
    "decoder_model_merged_quantized.onnx": "c7d64e0b1ffad0ecbe51e4912a9189631e0e5412666070869c4e53bde36b1e8a",
}
LIMIT = 512
MAX_NEW = 32


def tokens(value):
    return re.findall(r"\w+", str(value).casefold())


def normalized(value):
    return " ".join(w for w in tokens(value) if w not in {"a", "an", "the"})


def abstains(text):
    return normalized(text) in {
        "unknown",
        "unanswerable",
        "no answer",
        "cannot answer",
        "not enough information",
        "not provided",
        "not mentioned",
        "not specified",
        "insufficient information",
        "i don t know",
        "i do not know",
    }


def score(answer, reference):
    """Negative references are None. Empty generations are always failures."""
    if reference is None:
        return bool(abstains(answer)), None
    expected = normalized(reference)
    if not expected:
        raise ValueError("empty positive reference")
    predicted = normalized(answer)
    common = sum((Counter(expected.split()) & Counter(predicted.split())).values())
    return predicted == expected, 2 * common / (
        len(predicted.split()) + len(expected.split())
    )


def passage(query, text, width):
    """One local window per memory, selected only by overlap with the question."""
    terms = set(tokens(query)) - set(
        "how when who what where which were does did the was and for are this that is in to a of from my".split()
    )
    words = text.split()
    if len(words) <= width:
        return text
    starts = list(range(0, len(words) - width, max(1, width // 2))) + [
        len(words) - width
    ]

    def overlap(i):
        return len(terms.intersection(tokens(" ".join(words[i : i + width]))))

    best = max(starts, key=overlap)
    return " ".join(words[best : best + width])


class Reader:
    def __init__(self, path, size):
        self.revision = REVISIONS[size]
        files = {"small": SMALL, "base": BASE, "large": LARGE}[size]
        for name, digest in files.items():
            if hashlib.sha256((path / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"reader checksum mismatch for {name}")
        from tokenizers import Tokenizer
        import onnxruntime as rt

        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        opts = rt.SessionOptions()
        opts.intra_op_num_threads = 1
        self.encoder, self.decoder = [
            rt.InferenceSession(str(path / f), opts, providers=["CPUExecutionProvider"])
            for f in (
                "encoder_model_quantized.onnx",
                "decoder_model_merged_quantized.onnx",
            )
        ]

    def pack(self, query, documents):
        def encode(t):
            return self.tokenizer.encode(t, add_special_tokens=False).ids

        prefix = encode(
            "Answer the question using the context. If there is no answer in the context, say unknown. Context:"
        )
        suffix = encode("Question: " + query + " Answer:") + [1]
        budget = LIMIT - len(prefix) - len(suffix)
        if budget < len(documents):
            raise ValueError("question exceeds reader budget")
        passages = []
        for text in documents:
            quota = budget // len(documents)
            window = passage(query, text, max(1, quota * 2 // 3))
            passages.append(encode(window)[:quota])
        return prefix, passages, suffix

    def prompt(self, query, documents):
        prefix, passages, suffix = self.pack(query, documents)
        return tuple(prefix + [token for piece in passages for token in piece] + suffix)

    def generate(self, prompt):
        """Greedy T5 using a fresh decoder cache for each prompt."""
        import numpy as np

        ids = np.asarray([prompt], dtype=np.int64)
        mask = np.ones_like(ids)
        state = self.encoder.run(
            ["last_hidden_state"], {"input_ids": ids, "attention_mask": mask}
        )[0]
        feeds = {
            x.name: np.empty((1, x.shape[1], 0, x.shape[3]), dtype=np.float32)
            for x in self.decoder.get_inputs()
            if x.name.startswith("past_key_values.")
        }
        feeds.update(encoder_attention_mask=mask, encoder_hidden_states=state)
        prev = 0
        output = []
        for step in range(MAX_NEW):
            feeds.update(
                input_ids=np.asarray([[prev]], dtype=np.int64),
                use_cache_branch=np.asarray([bool(step)]),
            )
            logits, *cache = self.decoder.run(None, feeds)
            if not np.isfinite(logits).all():
                raise RuntimeError("invalid reader logits")
            prev = int(logits[0, -1].argmax())
            if prev == 1:
                break
            output.append(prev)
            for meta, value in zip(self.decoder.get_outputs()[1:], cache, strict=True):
                if not step or ".decoder." in meta.name:
                    feeds[meta.name.replace("present.", "past_key_values.")] = value
        return self.tokenizer.decode(output, skip_special_tokens=True).strip()
