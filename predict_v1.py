import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.preprocessing import normalize

NVIDIA_LOCAL = Path("models/nvidia_local")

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

def try_local_emb(text: str):
    cfg = NVIDIA_LOCAL / "config.json"
    if not cfg.exists():
        return None
    try:
        from transformers import AutoTokenizer, AutoModel
        tok = AutoTokenizer.from_pretrained(str(NVIDIA_LOCAL), local_files_only=True)
        mdl = AutoModel.from_pretrained(str(NVIDIA_LOCAL), local_files_only=True)
        mdl.eval()
        with torch.no_grad():
            enc = tok([text], padding=True, truncation=True, max_length=512, return_tensors="pt")
            out = mdl(**enc).last_hidden_state.mean(dim=1)
        return normalize(out.cpu().numpy().astype(np.float32))[0]
    except Exception:
        return None

def main():
    if len(sys.argv) < 2:
        print("Usage: python predict_v1.py <path_to_file>")
        sys.exit(1)

    target = Path(sys.argv[1])
    lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()[:30]
    text = "\n".join(lines)

    ckpt = torch.load("outputs_v1/model_v1.pt", map_location="cpu")
    classes = ckpt["classes"]
    dim = ckpt["dim"]
    use_fusion = bool(ckpt.get("use_fusion", False))
    alpha = float(ckpt.get("fusion_alpha", 0.7))
    char_dim = int(ckpt.get("char_dim", 4096))

    if use_fusion:
        emb = try_local_emb(text)
        hv = HashingVectorizer(
            n_features=char_dim,
            alternate_sign=False,
            analyzer="char_wb",
            ngram_range=(3, 5),
            norm="l2",
        )
        char_feat = hv.transform([text]).toarray().astype(np.float32)[0]
        if emb is not None and (len(emb) + len(char_feat)) == dim:
            feat = np.concatenate([emb, alpha * char_feat]).astype(np.float32)
        else:
            hv_fb = HashingVectorizer(
                n_features=dim,
                alternate_sign=False,
                analyzer="char_wb",
                ngram_range=(2, 4),
            )
            feat = hv_fb.transform([text]).toarray().astype(np.float32)[0]
        x = torch.tensor(feat, dtype=torch.float32).unsqueeze(0)
    else:
        vec = HashingVectorizer(
            n_features=dim,
            alternate_sign=False,
            analyzer="char_wb",
            ngram_range=(2, 4),
        )
        x = torch.tensor(vec.transform([text]).toarray(), dtype=torch.float32)

    model = HeadNet(dim, len(classes))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    with torch.no_grad():
        probs = torch.softmax(model(x), dim=1).squeeze(0)
        conf, idx = torch.max(probs, dim=0)

    print(f"File: {target}")
    print(f"Predicted Format: {classes[idx.item()]}")
    print(f"Confidence: {conf.item():.4f}")
    vals, idxs = torch.topk(probs, k=min(3, len(classes)))
    print("Top-3:")
    for v, i in zip(vals.tolist(), idxs.tolist()):
        print(f"  {classes[i]}: {v:.4f}")

if __name__ == "__main__":
    main()



