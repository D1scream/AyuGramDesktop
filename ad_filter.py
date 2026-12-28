"""Local ruBERT inference. One JSON request per line on stdin."""
from functools import lru_cache
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from sklearn.linear_model import LogisticRegression
from tokenizers import Tokenizer

root = Path(__file__).parent
tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
tokenizer.enable_truncation(max_length=512)
options = ort.SessionOptions()
options.intra_op_num_threads = 2
encoder = ort.InferenceSession(str(root / "model_optimized.onnx"), options,
                               providers=["CPUExecutionProvider"])
db = sqlite3.connect(root / "ratings.sqlite")
db.execute("CREATE TABLE IF NOT EXISTS ratings (digest BLOB PRIMARY KEY, vector BLOB, ad INTEGER)")


@lru_cache(maxsize=512)
def embed(text):
    tokens = tokenizer.encode(text)
    inputs = {"input_ids": tokens.ids, "attention_mask": tokens.attention_mask,
              "token_type_ids": tokens.type_ids}
    feed = {i.name: np.array([inputs[i.name]], dtype=np.int64) for i in encoder.get_inputs()}
    output = encoder.run(None, feed)[0]
    vector = output[0, 0] if output.ndim == 3 else output[0]
    return np.asarray(vector / np.linalg.norm(vector), dtype=np.float32)


def train():
    rows = db.execute("SELECT vector, ad FROM ratings").fetchall()
    labels = [ad for _, ad in rows]
    if min(labels.count(0), labels.count(1)) < 10:
        return None
    vectors = [np.frombuffer(blob, dtype=np.float32) for blob, _ in rows]
    return LogisticRegression(C=10, max_iter=500).fit(vectors, labels)


model = train()
for line in sys.stdin.buffer:
    request = json.loads(line)
    text = request["text"]
    digest = hashlib.sha256(text.encode()).digest()
    rating = request.get("ad")
    if rating is not None:
        with db:
            db.execute("INSERT OR REPLACE INTO ratings VALUES (?, ?, ?)",
                       (digest, embed(text).tobytes(), rating))
        model = train()
    row = db.execute("SELECT ad FROM ratings WHERE digest=?", (digest,)).fetchone()
    if row:
        score = row[0]
    elif model is None:
        score = 0.5
    else:
        score = float(model.predict_proba([embed(text)])[0, 1])
    print(json.dumps({"id": request["id"], "score": score}), flush=True)
