from pathlib import Path
import ast

proj = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1")
app_path = proj / "app_ui.py"
bak_path = proj / "app_ui.before_fix.py"

src = (bak_path if bak_path.exists() else app_path).read_text(encoding="utf-8", errors="replace").replace("\ufeff", "")

if "from bio_type import detect_bio_type" not in src:
    src = "from bio_type import detect_bio_type\n" + src

helper = '''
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
'''
if "def _bio_meta(" not in src:
    anchor = "def run_predict("
    pos = src.find(anchor)
    if pos != -1:
        src = src[:pos] + helper + "\n" + src[pos:]

marker = '"raw": out.strip()[-1200:],'
idx = src.find(marker)
if idx != -1 and '"bio_type"' not in src[idx:idx + 400]:
    inject = (
        '\n        "bio_type": _bio_meta(text_for_signals, file_path)[0],'
        '\n        "bio_reason": _bio_meta(text_for_signals, file_path)[1],'
    )
    src = src[:idx + len(marker)] + inject + src[idx + len(marker):]

kv = '<div class="kv"><b>نسبة ACGTN</b>'
if kv in src and "d.bio_type" not in src:
    add_kv = (
        '<div class="kv"><b>نوع المحتوى</b><span>${esc(d.bio_type || "-")}</span></div>'
        '<div class="kv"><b>السبب</b><span>${esc(d.bio_reason || "-")}</span></div>'
    )
    src = src.replace(kv, add_kv + kv, 1)

ast.parse(src)
app_path.write_text(src, encoding="utf-8")
print("FINAL_OK")