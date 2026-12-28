import json
import os
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import TensorDataset, DataLoader
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, confusion_matrix, roc_curve, auc
from sklearn.preprocessing import label_binarize
from sklearn.feature_extraction.text import HashingVectorizer
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_DIR = Path("data_raw")
OUT_DIR = Path("outputs_v1")
NVIDIA_LOCAL = Path("models/nvidia_local")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CANDIDATE_MODELS = [
    str(NVIDIA_LOCAL),
    "nvidia/NV-Embed-v2",
]

class HeadNet(nn.Module):
    def __init__(self, dim: int, n_classes: int):
        super().__init__()
        self.fc = nn.Sequential(
            nn.Linear(dim, 128),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(128, n_classes),
        )
    def forward(self, x):
        return self.fc(x)

def load_samples(data_dir: Path):
    classes = sorted([p.name for p in data_dir.iterdir() if p.is_dir()])
    label_map = {name: idx for idx, name in enumerate(classes)}
    texts, labels = [], []
    for name in classes:
        for f in sorted((data_dir / name).glob("*")):
            if f.is_file():
                lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()[:30]
                texts.append("\n".join(lines))
                labels.append(label_map[name])
    return texts, np.array(labels), classes

def try_nvidia_embeddings(texts, batch_size=8):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    last_err = "no local model files found"
    try:
        from transformers import AutoTokenizer, AutoModel
    except Exception as e:
        return None, None, f"transformers_import_error: {e}"

    for model_id in CANDIDATE_MODELS:
        p = Path(model_id)
        if p == NVIDIA_LOCAL and not (p / "config.json").exists():
            last_err = "models/nvidia_local has no config.json"
            continue
        try:
            tok = AutoTokenizer.from_pretrained(model_id, local_files_only=True, trust_remote_code=True)
            mdl = AutoModel.from_pretrained(model_id, local_files_only=True, trust_remote_code=True)
            mdl.eval()
            embs = []
            with torch.no_grad():
                for i in range(0, len(texts), batch_size):
                    batch = texts[i:i+batch_size]
                    enc = tok(batch, padding=True, truncation=True, max_length=256, return_tensors="pt")
                    out = mdl(**enc)
                    hidden = out.last_hidden_state if hasattr(out, "last_hidden_state") else out[0]
                    pooled = hidden.mean(dim=1).cpu().numpy()
                    embs.append(pooled)
            X = np.vstack(embs).astype(np.float32)
            return X, f"nvidia_local:{model_id}", None
        except Exception as e:
            last_err = f"{model_id} -> {e}"
    return None, "offline_fallback_char_ngrams", last_err

def main():
    texts, labels, classes = load_samples(DATA_DIR)
    X, backend, fallback_reason = try_nvidia_embeddings(texts)
    if X is not None:
        from sklearn.feature_extraction.text import HashingVectorizer
        from sklearn.preprocessing import normalize
        import numpy as np
        _emb = normalize(np.asarray(X, dtype=np.float32))
        _hv = HashingVectorizer(n_features=4096, alternate_sign=False, analyzer="char_wb", ngram_range=(3, 5), norm="l2")
        _char = _hv.transform(texts).toarray().astype(np.float32)
        X = np.hstack([_emb, 0.7 * _char]).astype(np.float32)
    if X is None:
        dim = 4096
        vec = HashingVectorizer(n_features=dim, alternate_sign=False, analyzer="char_wb", ngram_range=(2, 4))
        X = vec.transform(texts).toarray().astype(np.float32)

    strat = labels if len(np.unique(labels)) > 1 and min(np.bincount(labels)) >= 2 else None
    X_tr, X_te, y_tr, y_te = train_test_split(X, labels, test_size=0.25, random_state=42, stratify=strat)

    device = torch.device("cpu")
    model = HeadNet(X.shape[1], len(classes)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    crit = nn.CrossEntropyLoss()

    ds = TensorDataset(torch.tensor(X_tr), torch.tensor(y_tr, dtype=torch.long))
    dl = DataLoader(ds, batch_size=32, shuffle=True)

    losses = []
    for epoch in range(25):
        model.train()
        ep_loss = 0.0
        for bx, by in dl:
            bx, by = bx.to(device), by.to(device)
            opt.zero_grad()
            loss = crit(model(bx), by)
            loss.backward()
            opt.step()
            ep_loss += loss.item() * len(bx)
        losses.append(ep_loss / len(ds))

    model.eval()
    with torch.no_grad():
        logits = model(torch.tensor(X_te, dtype=torch.float32).to(device))
        probs = torch.softmax(logits, dim=1).numpy()
        preds = probs.argmax(axis=1)

    acc = float(accuracy_score(y_te, preds))
    cm = confusion_matrix(y_te, preds, labels=list(range(len(classes))))

    y_bin = label_binarize(y_te, classes=list(range(len(classes))))
    if y_bin.shape[1] == len(classes):
        fpr, tpr, _ = roc_curve(y_bin.ravel(), probs.ravel())
        roc_auc = float(auc(fpr, tpr))
    else:
        fpr, tpr, roc_auc = [0, 1], [0, 1], 0.0

    plt.figure()
    plt.plot(losses)
    plt.title("Training Loss")
    plt.xlabel("Epoch")
    plt.ylabel("Loss")
    plt.savefig(OUT_DIR / "loss.png", dpi=150, bbox_inches="tight")
    plt.close()

    plt.figure()
    plt.plot(fpr, tpr, label=f"micro AUC={roc_auc:.3f}")
    plt.legend()
    plt.title("ROC Curve")
    plt.savefig(OUT_DIR / "roc.png", dpi=150, bbox_inches="tight")
    plt.close()

    plt.figure(figsize=(8, 7))
    plt.imshow(cm, aspect="auto")
    plt.title("Confusion Matrix")
    plt.colorbar()
    plt.savefig(OUT_DIR / "cm.png", dpi=150, bbox_inches="tight")
    plt.close()

    torch.save({"classes": classes, "dim": X.shape[1], "backend": backend, "state_dict": model.state_dict(), "use_fusion": True, "fusion_alpha": 0.7, "char_dim": 4096}, OUT_DIR / "model_v1.pt")

    summary = {
        "device": "cpu",
        "backend": backend,
        "fallback_reason": fallback_reason,
        "n_classes": len(classes),
        "n_samples": len(texts),
        "accuracy": round(acc, 4),
        "micro_roc_auc": round(roc_auc, 4),
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
