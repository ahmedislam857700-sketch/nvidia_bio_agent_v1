import os
from pathlib import Path
from bio_type import detect_bio_type
from format_rules import detect
from chatbot import reply
import json
import re
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data_raw"
OUT_DIR = ROOT / "outputs_v1"
MODEL_DIR = ROOT / "models" / "nvidia_local"
MODEL_PT = OUT_DIR / "model_v1.pt"
ALLOWED_OUT = {
    "cm.png": "image/png",
    "Loss.png": "image/png",
    "roc.png": "image/png",
    "summary.json": "application/json; charset=utf-8",
}

DESCS = {
    "FASTA": "Text format for DNA, RNA or protein sequences; each record starts with >.",
    "FASTQ": "Sequencing reads with per-base quality scores.",
    "VCF": "Variant Call Format for SNPs and indels.",
    "SAM": "Text format for sequence alignments.",
    "BAM": "Compressed binary version of SAM.",
    "BED": "Tab-separated genomic intervals (chrom, start, end).",
    "GFF": "General Feature Format for genome annotations.",
    "GTF": "Gene Transfer Format for genes and transcripts.",
    "PDB": "3D structures of proteins and molecules.",
    "BIGBED": "Indexed binary version of BED.",
    "MAF": "Mutation annotations or multiple alignments.",
}

ALIASES = {
    "reads": "FASTQ", "variants": "VCF", "alignment": "SAM", "protein": "PDB", "3d": "PDB",
    
    
    
    
    
    
    
    
    
}

SUMMARY = {}
try:
    SUMMARY = json.loads((OUT_DIR / "summary.json").read_text(encoding="utf-8"))
except Exception as e:
    SUMMARY = {"error": str(e)}

META = {}
CLASSES = []
try:
    import torch
    try:
        ckpt = torch.load(MODEL_PT, map_location="cpu")
    except Exception:
        ckpt = torch.load(MODEL_PT, map_location="cpu", weights_only=False)
    cls_raw = ckpt.get("classes", [])
    if isinstance(cls_raw, list):
        CLASSES = [str(c) for c in cls_raw]
    META = {
        "dim": ckpt.get("dim"),
        "use_fusion": ckpt.get("use_fusion"),
        "char_dim": ckpt.get("char_dim"),
        "fusion_alpha": ckpt.get("fusion_alpha"),
        "backend": ckpt.get("backend"),
        "classes_count": len(CLASSES) if CLASSES else ckpt.get("classes"),
    }
except Exception as e:
    META = {"error": str(e)}

FORMATS = {}
if DATA_DIR.exists():
    for d in sorted(DATA_DIR.iterdir(), key=lambda x: x.name.lower()):
        if not d.is_dir():
            continue
        files = sorted([f for f in d.rglob("*") if f.is_file()])
        samples = []
        total_bytes = 0
        for f in files:
            try:
                total_bytes += f.stat().st_size
            except Exception:
                pass
        for f in files[:3]:
            try:
                txt = f.read_text(encoding="utf-8", errors="replace")[:900]
            except Exception:
                txt = ""
            samples.append({"path": str(f.relative_to(ROOT)), "name": f.name, "snippet": txt})
        blobs = []
        for f in files[:25]:
            try:
                blobs.append((str(f.relative_to(ROOT)), f.name, f.read_text(encoding="utf-8", errors="replace")[:2500]))
            except Exception:
                pass
        FORMATS[d.name] = {
            "name": d.name,
            "count": len(files),
            "size_kb": round(total_bytes / 1024, 1),
            "desc": DESCS.get(d.name.upper(), "One of the 30 bioinformatics formats in this project."),
            "samples": samples,
            "blobs": blobs,
        }

SEM = {"ready": False, "error": None, "model": None, "names": [], "embs": None}

def init_semantic():
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
        try:
            model = SentenceTransformer(str(MODEL_DIR), local_files_only=True)
        except TypeError:
            model = SentenceTransformer(str(MODEL_DIR))
        names = list(FORMATS.keys())
        docs = [
            f"{k} bioinformatics file format. {FORMATS[k]['desc']} "
            + " ".join(s["snippet"][:220] for s in FORMATS[k]["samples"][:1])
            for k in names
        ]
        if names:
            embs = model.encode(docs, normalize_embeddings=True)
            SEM["model"] = model
            SEM["names"] = names
            SEM["embs"] = np.asarray(embs, dtype=np.float32)
            SEM["ready"] = True
    except Exception as e:
        SEM["error"] = str(e)

def inspect_text_signals(text):
    raw = text or ""
    lines = [ln.rstrip("\r") for ln in raw.splitlines()]
    non_empty = [ln for ln in lines if ln.strip()]
    first = non_empty[0] if non_empty else ""

    acgt_chars = sum(1 for c in raw.upper() if c in "ACGTN")
    alpha_chars = sum(1 for c in raw if c.isalpha())
    tab_lines = sum(1 for ln in non_empty if "\t" in ln)
    avg_len = round(sum(len(ln) for ln in non_empty) / max(1, len(non_empty)), 1)

    signals = []
    structural_hint = None
    if first.startswith(">"):
        signals.append("Starts with '>' (FASTA header)")
        structural_hint = "FASTA"
    if first.startswith("@") and any(ln.strip() == "+" for ln in non_empty[:8]):
        signals.append("@ and + lines (FASTQ reads)")
        structural_hint = "FASTQ"
    if "##fileformat" in raw or "#CHROM" in raw:
        signals.append("##fileformat or #CHROM header (VCF)")
        structural_hint = "VCF"
    if first.startswith("@HD") or first.startswith("@SQ"):
        signals.append("SAM header (@HD / @SQ)")
        structural_hint = "SAM"
    if re.search(r"\b(ATOM|HETATM)\b", raw):
        signals.append("ATOM/HETATM coordinates (PDB)")
        structural_hint = "PDB"
    if not signals:
        signals.append("No standard header found.")

    return {
        "lines": len(lines),
        "non_empty_lines": len(non_empty),
        "chars": len(raw),
        "avg_line_len": avg_len,
        "tab_lines": tab_lines,
        "acgt_ratio": round((acgt_chars / max(1, alpha_chars)) * 100, 1),
        "structural_hint": structural_hint,
        "signals": signals,
    }

def search_formats(query):
    q_raw = (query or "").strip()
    q_norm = re.sub(r"\s+", " ", q_raw.lower())
    mapped = ALIASES.get(q_norm, q_raw)
    m_low = mapped.lower()

    sem_scores = {}
    if q_raw and SEM["ready"]:
        try:
            import numpy as np
            qv = np.asarray(SEM["model"].encode([mapped], normalize_embeddings=True)[0], dtype=np.float32)
            sims = SEM["embs"] @ qv
            for name, sc in zip(SEM["names"], sims):
                sem_scores[name] = float(sc)
        except Exception:
            pass

    exact_exists = False
    scored = []
    for name, info in FORMATS.items():
        n_low = name.lower()
        score = 0.0
        reasons = []
        matched_files = []

        if not q_raw:
            score = 1.0
        else:
            if n_low == m_low or n_low == q_norm:
                score += 4.0
                exact_exists = True
                reasons.append("Exact format match")
            elif m_low in n_low or q_norm in n_low:
                score += 2.0
                reasons.append("Partial name match")
            if info["desc"] and (m_low in info["desc"].lower() or q_norm in info["desc"].lower()):
                score += 1.2
                reasons.append("Mentioned in description")
            for rel, fname, blob in info["blobs"]:
                if m_low in fname.lower() or m_low in blob.lower() or q_norm in blob.lower():
                    idx = blob.lower().find(m_low if m_low in blob.lower() else q_norm)
                    snip = blob[max(0, idx - 50): idx + 140] if idx >= 0 else blob[:160]
                    matched_files.append({"path": rel, "name": fname, "preview": snip})
                    if len(matched_files) >= 3:
                        break
            if matched_files:
                score += 1.1
                reasons.append(f"Found in {len(matched_files)}+ files")
            sc = sem_scores.get(name)
            if sc is not None:
                score += max(0.0, sc) * 1.5
                reasons.append(f"Semantic similarity {round(sc * 100, 1)}%")

        scored.append({
            "name": name,
            "count": info["count"],
            "size_kb": info["size_kb"],
            "desc": info["desc"],
            "samples": info["samples"],
            "matched_files": matched_files,
            "score": round(score, 3),
            "semantic": round(sem_scores[name] * 100, 1) if name in sem_scores else None,
            "reasons": reasons,
        })

    scored.sort(key=lambda r: (-r["score"], r["name"].lower()))
    if not q_raw:
        shown = scored
        mode = "all"
    else:
        strong = [r for r in scored if r["score"] >= 0.45 or r["matched_files"]]
        shown = strong[:12] if strong else scored[:5]
        mode = "exact" if exact_exists else ("matched" if strong else "nearest")

    return {
        "query": q_raw,
        "mapped": mapped if mapped != q_raw else None,
        "exact_exists": exact_exists,
        "mode": mode,
        "total_formats": len(FORMATS),
        "semantic_ready": SEM["ready"],
        "semantic_error": SEM["error"],
        "results": shown,
    }

def parse_real_top_k(out):
    items = []
    block = re.search(r"Top-3:\s*\r?\n((?:\s+[A-Za-z0-9_.-]+:\s*[0-9.]+\r?\n?)+)", out)
    target = block.group(1) if block else out
    for m in re.finditer(r"^\s*(?:[-*]\s*)?(?:Top-?\d*\s*[:\-]?\s*)?([A-Za-z0-9_.-]+)\s*[:=]\s*([0-9.]+)%?\s*$", target, re.M):
        fmt, val = m.group(1).strip(), float(m.group(2))
        if fmt.lower() in {"predicted", "confidence", "file", "top-3"}:
            continue
        prob = val / 100.0 if val > 1.0 else val
        items.append({"format": fmt, "confidence": round(prob, 4)})
    return items[:3]

def _bio_meta(text_for_signals="", file_path=None):
    sample = (text_for_signals or "").strip()
    if not sample and file_path:
        try:
            sample = Path(file_path).read_text(encoding="utf-8", errors="ignore")[:4000]
        except Exception:
            sample = ""
    try:
        info = detect_bio_type(sample)
        return info.get("type", "Unknown"), info.get("reason", "")
    except Exception:
        return "Unknown", "check failed"

def run_predict(file_path, text_for_signals="", source_name=""):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    try:
        p = subprocess.run(
            [sys.executable, str(ROOT / "predict_v1.py"), str(file_path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=60,
        )
        out = (p.stdout or "") + "\n" + (p.stderr or "")
    except Exception as e:
        out = str(e)

    m_fmt = re.search(r"Predicted Format:\s*(.+)", out)
    m_conf = re.search(r"Confidence:\s*([0-9.]+)", out)
    pred = m_fmt.group(1).strip() if m_fmt else (CLASSES[0] if CLASSES else "Unknown")
    conf = float(m_conf.group(1)) if m_conf else 0.0

    real_top3 = parse_real_top_k(out)
    top3_is_model = len(real_top3) > 0
    if not top3_is_model:
        top3 = [{"format": pred, "confidence": round(conf, 4)}]
    else:
        top3 = real_top3

    if not text_for_signals:
        try:
            text_for_signals = Path(file_path).read_text(encoding="utf-8", errors="replace")[:2000]
        except Exception:
            text_for_signals = ""

    signals = inspect_text_signals(text_for_signals)
    fmt_info = FORMATS.get(pred) or next((v for k, v in FORMATS.items() if k.lower() == pred.lower()), None)
    hint, rule = detect(text_for_signals, source_name or str(file_path))
    model_guess = pred
    if hint:
        pred = hint
        fmt_info = FORMATS.get(pred)
    agreement = None
    if hint:
        agreement = hint.lower() == model_guess.lower()

    return {
        "ok": True,
        "rule": rule,
        "model_guess": model_guess,
        "source_name": source_name or Path(file_path).name,
        "predicted": pred,
        "confidence": conf,
        "top3": top3,
        "top3_is_model": top3_is_model,
        "structural_hint": hint,
        "agreement": agreement,
        "signals": signals,
        "format_desc": fmt_info["desc"] if fmt_info else "One of the 30 supported formats.",
        "format_count": fmt_info["count"] if fmt_info else None,
        "raw": out.strip()[-1200:],
        "bio_type": _bio_meta(text_for_signals, file_path)[0],
        "bio_reason": _bio_meta(text_for_signals, file_path)[1],
    }

HTML = r"""<!DOCTYPE html>
<html lang="en" dir="ltr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nvidia Bio Agent v1</title>
<style>
  :root { --bg:#060c18; --card:#0f192d; --card2:#162442; --line:#24385c; --text:#eef4fc; --muted:#9cb0cf; --accent:#22c55e; --accent2:#38bdf8; --warn:#f59e0b; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:Segoe UI,Tahoma,Arial,sans-serif; background:radial-gradient(circle at 85% 0%,#172d54,var(--bg) 52%); color:var(--text); }
  .wrap { max-width:1200px; margin:0 auto; padding:22px; }
  header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:14px; background:rgba(15,25,45,0.85); border:1px solid var(--line); border-radius:16px; padding:16px 20px; margin-bottom:16px; }
  h1 { margin:0; font-size:24px; letter-spacing:0.2px; direction:ltr; text-align:left; }
  .badges { display:flex; flex-wrap:wrap; gap:8px; }
  .badge { background:var(--card2); border:1px solid var(--line); padding:6px 12px; border-radius:999px; font-size:12px; color:#d8e7ff; }
  .badge.ok { border-color:#15803d; color:#86efac; }
  .tabs { display:flex; gap:8px; margin-bottom:16px; flex-wrap:wrap; }
  .tab { background:var(--card); color:var(--text); border:1px solid var(--line); padding:11px 18px; border-radius:11px; cursor:pointer; font-size:14px; font-weight:600; }
  .tab.active { background:#1d4070; border-color:var(--accent2); }
  .panel { display:none; }
  .panel.active { display:block; }
  .search-box { display:flex; gap:8px; margin-bottom:12px; flex-wrap:wrap; }
  input[type=text], textarea { flex:1; min-width:220px; background:#091120; color:var(--text); border:1px solid var(--line); border-radius:10px; padding:12px; font-size:15px; outline:none; }
  input[type=text]:focus, textarea:focus { border-color:var(--accent2); }
  button.btn { background:var(--accent); color:#052e16; border:none; border-radius:10px; padding:10px 18px; font-weight:700; cursor:pointer; }
  button.btn2 { background:#183256; color:var(--text); border:1px solid var(--accent2); border-radius:8px; padding:7px 12px; cursor:pointer; font-size:13px; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:14px; }
  .chip { background:var(--card); border:1px solid var(--line); color:#cbd5e1; padding:5px 11px; border-radius:999px; font-size:12px; cursor:pointer; }
  .chip:hover { border-color:var(--accent2); }
  .status { padding:11px 15px; border-radius:11px; margin-bottom:14px; font-size:13px; border:1px solid var(--line); background:var(--card); line-height:1.6; }
  .status.found { border-color:#15803d; }
  .status.nearest { border-color:var(--warn); }
  .grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); gap:14px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; }
  .card-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
  .fmt { font-size:19px; font-weight:700; color:#7dd3fc; direction:ltr; }
  .meta { color:var(--muted); font-size:12px; }
  .desc { font-size:13px; line-height:1.7; margin:8px 0; color:#e0eaf8; }
  .tags { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0; }
  .tag { background:#091120; border:1px solid var(--line); border-radius:6px; padding:2px 8px; font-size:11px; color:#93c5fd; }
  pre { background:#070c16; border:1px solid #1f3050; border-radius:8px; padding:10px; font-size:12px; overflow:auto; max-height:180px; direction:ltr; text-align:left; color:#cbd5e1; margin:8px 0; }
  .res-box { margin-top:14px; padding:16px; border-radius:12px; background:#0b1d24; border:1px solid #1e5b73; font-size:13px; line-height:1.75; }
  .warn-box { margin-top:10px; padding:10px 12px; border-radius:9px; background:#2b1d07; border:1px solid var(--warn); color:#fde68a; font-size:12px; }
  .ok-box { margin-top:10px; padding:10px 12px; border-radius:9px; background:#0c2419; border:1px solid #15803d; color:#86efac; font-size:12px; }
  .kv-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; margin:10px 0; }
  .kv { background:#081222; border:1px solid var(--line); border-radius:9px; padding:9px 11px; }
  .kv b { display:block; font-size:11px; color:var(--muted); }
  .kv span { font-size:14px; font-weight:700; color:#e2eeff; direction:ltr; display:inline-block; }
  .bar-row { margin:6px 0; }
  .bar-label { display:flex; justify-content:space-between; font-size:12px; margin-bottom:3px; }
  .bar-bg { height:8px; background:#091322; border-radius:999px; overflow:hidden; }
  .bar-fill { height:100%; background:linear-gradient(90deg,var(--accent2),var(--accent)); }
  .plots { display:grid; grid-template-columns:repeat(auto-fit, minmax(290px, 1fr)); gap:14px; margin-top:14px; }
  .plots img { width:100%; border-radius:10px; background:#fff; }
  .chart-bar { display:flex; align-items:center; gap:10px; margin:5px 0; font-size:12px; }
  .chart-name { width:95px; direction:ltr; text-align:left; color:#93c5fd; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .chart-track { flex:1; height:10px; background:#091120; border-radius:999px; overflow:hidden; }
  .chart-val { width:95px; text-align:left; color:var(--muted); }
  .note-ok { color:#86efac; font-size:12px; margin-top:6px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Nvidia Bio Agent v1</h1>
    <div class="badges" id="badges"></div>
  </header>

  <div class="tabs">
    <button class="tab active" onclick="showTab('search', this)">Explore formats</button>
    <button class="tab" onclick="showTab('classify', this)">Classify</button>
    <button class="tab" onclick="showTab('metrics', this)">Evaluation</button>
    <button class="tab" onclick="showTab('chat', this)">Chatbot</button>
  </div>

  <div id="tab-search" class="panel active">
    <div class="search-box">
      <input id="q" type="text" placeholder="Format name (FASTQ, VCF, BED) or keyword" onkeydown="if(event.key==='Enter') doSearch()">
      <button class="btn" onclick="doSearch()">Search</button>
      <button class="btn2" onclick="document.getElementById('q').value=''; doSearch()">Show all</button>
    </div>
    <div class="chips" id="chips"></div>
    <div id="search-status"></div>
    <div class="grid" id="results"></div>
  </div>

  <div id="tab-classify" class="panel">
    <div class="card">
      <textarea id="snippet" rows="9" dir="ltr" placeholder="Paste file content here"></textarea>
      <div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <button class="btn" onclick="classifyText()">Analyze</button>
        <input id="file-input" type="file" onchange="uploadFile()" style="color:var(--muted);font-size:12px">
        <button class="btn2" onclick="copyReport()">Copy report</button>
      </div>
      <div id="copy-note" class="note-ok"></div>
      <div id="cls-out"></div>
    </div>
  </div>

  <div id="tab-chat" class="panel"><div class="card">
    <div id="chat-log" style="white-space:pre-wrap;line-height:1.7;max-height:380px;overflow:auto"></div>
    <div class="search-box"><input id="chat-in" type="text" placeholder="Ask about a format" onkeydown="if(event.key==='Enter') sendChat()"><button class="btn" onclick="sendChat()">Send</button></div>
  </div></div>

  <div id="tab-metrics" class="panel">
    <div class="kv-grid" id="metrics-kpis" style="margin-bottom:14px"></div>
    <div class="card" style="margin-bottom:14px">
      <div class="card-head">
        <h3 style="margin:0">Samples per format</h3>
        <div class="meta" id="dist-totals"></div>
      </div>
      <div id="dist-chart" style="margin-top:10px"></div>
    </div>
    <div class="plots" style="margin-bottom:14px">
      <div class="card">
        <div class="card-head" style="margin-bottom:8px"><strong>Confusion Matrix</strong><span class="meta">cm.png</span></div>
        <img src="/outputs/cm.png" alt="cm.png">
        <div class="meta" style="margin-top:8px">Predicted vs. true format on the training data.</div>
      </div>
      <div class="card">
        <div class="card-head" style="margin-bottom:8px"><strong>Training Loss</strong><span class="meta">Loss.png</span></div>
        <img src="/outputs/Loss.png" alt="Loss.png">
        <div class="meta" style="margin-top:8px">Loss during training.</div>
      </div>
      <div class="card">
        <div class="card-head" style="margin-bottom:8px"><strong>ROC Curve</strong><span class="meta">roc.png</span></div>
        <img src="/outputs/roc.png" alt="roc.png">
        <div class="meta" style="margin-top:8px">Micro ROC-AUC.</div>
      </div>
    </div>
    <div class="card">
      <div class="card-head" style="margin-bottom:8px">
        <h3 style="margin:0">summary.json &amp; model_v1.pt</h3>
        <button class="btn2" onclick="copyMetricsJson()">Copy summary</button>
      </div>
      <div id="metrics-copy-note" class="note-ok"></div>
      <pre id="summary-json"></pre>
    </div>
  </div>
</div>

<script>
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let LAST_REPORT = '';

function showTab(id, el) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
  if (el) el.classList.add('active');
}

async function loadInfo() {
  const r = await fetch('/api/info');
  const d = await r.json();
  const s = d.summary || {};
  const m = d.meta || {};
  document.getElementById('badges').innerHTML = [
    `<span class="badge ok">Offline</span>`,
    `<span class="badge">${esc(s.n_classes ?? d.formats.length)} Formats</span>`,
    `<span class="badge">${esc(s.n_samples ?? '-')} Samples</span>`,
    `<span class="badge ok">Acc ${esc(s.accuracy ?? '-')}</span>`,
    `<span class="badge ok">AUC ${esc(s.micro_roc_auc ?? '-')}</span>`,
    `<span class="badge">dim ${esc(m.dim ?? '-')}</span>`,
  ].join('');
  const payloadJson = JSON.stringify({summary: s, model_v1_metadata: m}, null, 2);
  window.__METRICS_JSON__ = payloadJson;
  document.getElementById('summary-json').textContent = payloadJson;
  document.getElementById('metrics-kpis').innerHTML = [
    `<div class="kv"><b>Accuracy</b><span>${esc(s.accuracy ?? '-')}</span></div>`,
    `<div class="kv"><b>Micro ROC-AUC</b><span>${esc(s.micro_roc_auc ?? '-')}</span></div>`,
    `<div class="kv"><b>Classes</b><span>${esc(s.n_classes ?? d.formats.length)}</span></div>`,
    `<div class="kv"><b>Samples</b><span>${esc(s.n_samples ?? '-')}</span></div>`,
    `<div class="kv"><b>Fusion Dim</b><span>${esc(m.dim ?? '-')}</span></div>`,
  ].join('');
  document.getElementById('chips').innerHTML = (d.formats || []).map(f =>
    `<span class="chip" data-f="${esc(f)}" onclick="quickSearch(this.dataset.f)">${esc(f)}</span>`
  ).join('');

  const stats = (d.stats || []).slice().sort((a, b) => (b.count || 0) - (a.count || 0));
  const totalFiles = stats.reduce((acc, x) => acc + (x.count || 0), 0);
  const totalKb = stats.reduce((acc, x) => acc + (x.size_kb || 0), 0).toFixed(1);
  document.getElementById('dist-totals').textContent = `Total: ${totalFiles} files, ${totalKb} KB`;
  const maxC = Math.max(1, ...stats.map(x => x.count || 0));
  document.getElementById('dist-chart').innerHTML = stats.map(x => {
    const pct = Math.round(((x.count || 0) / maxC) * 100);
    return `<div class="chart-bar">
      <div class="chart-name">${esc(x.name)}</div>
      <div class="chart-track"><div class="bar-fill" style="width:${pct}%"></div></div>
      <div class="chart-val">${esc(x.count)} • ${esc(x.size_kb)} KB</div>
    </div>`;
  }).join('');
  doSearch();
}

function quickSearch(val) {
  document.getElementById('q').value = val;
  doSearch();
}

async function doSearch() {
  const q = document.getElementById('q').value.trim();
  const r = await fetch('/api/search?q=' + encodeURIComponent(q));
  const d = await r.json();
  const st = document.getElementById('search-status');
  const mapNote = d.mapped ? ` → <strong>${esc(d.mapped)}</strong>` : '';

  if (!q) {
    st.innerHTML = `<div class="status">${d.results.length} / ${d.total_formats}</div>`;
  } else if (d.mode === 'exact') {
    st.innerHTML = `<div class="status found">✓ ${esc(q)}${mapNote}</div>`;
  } else if (d.mode === 'matched') {
    st.innerHTML = `<div class="status found">${d.results.length} results for "${esc(q)}"${mapNote}</div>`;
  } else {
    st.innerHTML = `<div class="status nearest">Closest ${d.results.length} formats for "${esc(q)}"${mapNote}</div>`;
  }

  document.getElementById('results').innerHTML = d.results.map((item, idx) => {
    const sample = item.samples && item.samples[0];
    const sampleHtml = sample
      ? `<div class="meta"><code>${esc(sample.path)}</code></div>
         <pre>${esc(sample.snippet)}</pre>
         <button class="btn2" data-path="${esc(sample.path)}" onclick="testSample(this.dataset.path, 'res-${idx}')">Test</button>
         <div id="res-${idx}"></div>`
      : `<div class="meta">No samples.</div>`;
    return `<div class="card">
      <div class="card-head">
        <div class="fmt">${esc(item.name)}</div>
        <div class="meta">${esc(item.count)} files, ${esc(item.size_kb)} KB</div>
      </div>
      <div class="desc">${esc(item.desc)}</div>
      <div class="tags">${(item.reasons || []).map(x => `<span class="tag">${esc(x)}</span>`).join('')}</div>
      ${sampleHtml}
    </div>`;
  }).join('');
}

function renderReport(d, label) {
  const sig = d.signals || {};
  const top3Html = (d.top3 || []).map(t => {
    const pct = (t.confidence * 100).toFixed(2);
    return `<div class="bar-row">
      <div class="bar-label"><span>${esc(t.format)}</span><span>${pct}%</span></div>
      <div class="bar-bg"><div class="bar-fill" style="width:${Math.min(100, pct)}%"></div></div>
    </div>`;
  }).join('');
  const topNote = d.top3_is_model
    ? '<div class="meta">Probabilities from the model.</div>'
    : '<div class="meta">Only the top result is available.</div>';

  let agreeHtml = '';
  if (d.agreement === true) {
    agreeHtml = `<div class="ok-box">The model and the file structure agree (${esc(d.predicted)}).</div>`;
  } else if (d.agreement === false) {
    agreeHtml = `<div class="warn-box">The model guessed <strong>${esc(d.model_guess)}</strong>, but the file signature says <strong>${esc(d.structural_hint)}</strong>.</div>`;
  }

  const sigs = (sig.signals || []).map(x => `<li>${esc(x)}</li>`).join('');
  LAST_REPORT = `Source: ${label}\nPredicted: ${d.predicted}\nConfidence: ${d.rule ? 'rule match' : (d.confidence*100).toFixed(2)+'%'}\nStructural Hint: ${d.structural_hint || 'N/A'}\nLines: ${sig.lines ?? '-'} | ACGT%: ${sig.acgt_ratio ?? '-'}% | Tab lines: ${sig.tab_lines ?? '-'}`;

  return `<div class="res-box">
    <div><strong>Source:</strong> <code>${esc(label)}</code> &nbsp;|&nbsp; <strong>Result:</strong> <span class="fmt" style="font-size:16px">${esc(d.predicted)}</span> &nbsp;|&nbsp; <strong>Confidence:</strong> ${d.rule ? 'Rule match: ' + esc(d.rule) : (d.confidence * 100).toFixed(2) + '% (model guess, please verify)'}</div>
    <div class="desc">${esc(d.format_desc || '')} ${d.format_count != null ? `(${esc(d.format_count)} files)` : ''}</div>
    ${agreeHtml}
    <div class="kv-grid">
      <div class="kv"><b>Lines</b><span>${esc(sig.lines ?? '-')}</span></div>
      <div class="kv"><b>Average line length</b><span>${esc(sig.avg_line_len ?? '-')}</span></div>
      <div class="kv"><b>Content type</b><span>${esc(d.bio_type || "-")}</span></div><div class="kv"><b>Reason</b><span>${esc(d.bio_reason || "-")}</span></div><div class="kv"><b>ACGTN ratio</b><span>${esc(sig.acgt_ratio ?? '-')}%</span></div>
      <div class="kv"><b>Tab lines</b><span>${esc(sig.tab_lines ?? '-')}</span></div>
    </div>
    <div style="margin-top:8px"><strong>Prediction:</strong>${d.rule ? '' : top3Html + topNote}</div>
    <div style="margin-top:8px"><strong>Structure signals:</strong><ul style="margin:4px 0;padding-left:18px">${sigs}</ul></div>
    <details style="margin-top:6px"><summary class="meta" style="cursor:pointer">Log</summary><pre>${esc(d.raw || '')}</pre></details>
  </div>`;
}

async function testSample(path, outId) {
  const el = document.getElementById(outId);
  el.innerHTML = `<div class="res-box">...</div>`;
  const r = await fetch('/api/test', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({path}) });
  const d = await r.json();
  el.innerHTML = renderReport(d, path);
}

async function classifyText() {
  const text = document.getElementById('snippet').value;
  const el = document.getElementById('cls-out');
  if (!text.trim()) {
    el.innerHTML = `<div class="warn-box">Paste some content or choose a file first.</div>`;
    return;
  }
  el.innerHTML = `<div class="res-box">Analyzing...</div>`;
  const r = await fetch('/api/classify', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text}) });
  const d = await r.json();
  el.innerHTML = renderReport(d, 'Manual Input');
}

async function uploadFile() {
  const inp = document.getElementById('file-input');
  const file = inp.files && inp.files[0];
  if (!file) return;
  const text = await file.text();
  document.getElementById('snippet').value = text.slice(0, 4000);
  const el = document.getElementById('cls-out');
  el.innerHTML = `<div class="res-box">Analyzing ${esc(file.name)}...</div>`;
  const r = await fetch('/api/classify', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({text: text.slice(0, 8000), name: file.name})
  });
  const d = await r.json();
  el.innerHTML = renderReport(d, file.name);
}

function copyReport() {
  if (!LAST_REPORT) return;
  navigator.clipboard?.writeText(LAST_REPORT);
  document.getElementById('copy-note').textContent = 'Copied ✓';
}

function copyMetricsJson() {
  if (!window.__METRICS_JSON__) return;
  navigator.clipboard?.writeText(window.__METRICS_JSON__);
  document.getElementById('metrics-copy-note').textContent = 'Summary copied ✓';
}

async function sendChat() {
  const i = document.getElementById('chat-in'), q = i.value.trim();
  if (!q) return;
  i.value = '';
  const r = await fetch('/api/chat', {method:'POST', body: JSON.stringify({message: q})});
  const d = await r.json();
  const log = document.getElementById('chat-log');
  log.textContent += `You: ${q}\nAssistant: ${d.reply}\n\n`;
  log.scrollTop = log.scrollHeight;
}

loadInfo();
</script>
</body>
</html>
"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            data = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path == "/api/info":
            stats = [{"name": k, "count": v["count"], "size_kb": v["size_kb"]} for k, v in FORMATS.items()]
            self.send_json({"summary": SUMMARY, "meta": META, "formats": list(FORMATS.keys()), "stats": stats})
            return
        if parsed.path == "/api/search":
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0]
            self.send_json(search_formats(q))
            return
        if parsed.path.startswith("/outputs/"):
            fname = parsed.path[len("/outputs/"):]
            if fname in ALLOWED_OUT:
                fpath = OUT_DIR / fname
                if fpath.is_file():
                    data = fpath.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", ALLOWED_OUT[fname])
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(body) if body.strip() else {}
        except Exception:
            payload = {}

        if self.path == "/api/chat":
            self.send_json({"reply": reply(str(payload.get("message", "")), DESCS, list(FORMATS))})
            return

        if self.path == "/api/test":
            rel = payload.get("path", "")
            target = (ROOT / rel).resolve()
            try:
                target.relative_to(ROOT.resolve())
            except ValueError:
                target = ROOT / "test_sample.fasta"
            if not target.is_file():
                target = ROOT / "test_sample.fasta"
            self.send_json(run_predict(target))
            return

        if self.path == "/api/classify":
            text = str(payload.get("text") or "")
            src_name = str(payload.get("name") or "Manual Input")
            if not text.strip():
                self.send_json({"ok": False, "error": "Empty input"}, 400)
                return
            suffix = Path(src_name).suffix if "." in src_name else ".txt"
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", suffix=suffix, delete=False, encoding="utf-8") as tf:
                    tf.write(text)
                    tmp = Path(tf.name)
                self.send_json(run_predict(tmp, text_for_signals=text, source_name=src_name))
            finally:
                if tmp and tmp.exists():
                    try:
                        tmp.unlink()
                    except Exception:
                        pass
            return

        self.send_response(404)
        self.end_headers()

if __name__ == "__main__":
    threading.Thread(target=init_semantic, daemon=True).start()
    url = "http://127.0.0.1:8000"
    print(f"Running offline UI at {url}  (Ctrl+C to stop)")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()


