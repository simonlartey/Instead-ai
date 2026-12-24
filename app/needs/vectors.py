"""Turns a sentence into numbers, so that similar meanings are close.

The model is all-MiniLM-L6-v2 (Apache License 2.0). It and its two
libraries are only in the image of infra/needs, never in the web app.
Nothing is downloaded here, and no other service is called.
"""

import os
from pathlib import Path

import numpy as np
import onnxruntime
from tokenizers import Tokenizer


MODEL_FOLDER = Path(os.environ.get("NEEDS_MODEL_FOLDER", "/srv/model"))
# The model was made for at most this many pieces of words.
MAX_TOKENS = 256


class SentenceVectors:
    def __init__(self, folder: Path = MODEL_FOLDER) -> None:
        options = onnxruntime.SessionOptions()
        # The other containers need the processor too.
        options.intra_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            str(folder / "model.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.no_padding()
        self._tokenizer.enable_truncation(MAX_TOKENS)

    def __call__(self, text: str) -> list[float]:
        """Return the mean of the vectors of all pieces, of length 1."""

        ids = np.array([self._tokenizer.encode(text).ids], dtype=np.int64)
        pieces = self._session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0][0]
        mean = pieces.mean(axis=0)

        return (mean / np.linalg.norm(mean)).tolist()
