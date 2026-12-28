from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
raw = p.read_bytes()
raw = raw.replace(b"\xef\xbb\xbf", b"")
src = raw.decode("utf-8", errors="replace").replace("\ufeff", "")

# إزالة أي حقن مكرر لـ from bio_type import detect_bio_type
src = src.replace("from bio_type import detect_bio_type\n", "")
src = "from bio_type import detect_bio_type\n" + src

# دالة آمنة لحساب نوع المحتوى
helper = (
    "def _safe_bio_type(txt):\n"
    "    try:\n"
    "        d = detect_bio_type(txt or '')\n"
    "        return d.get('type', ''), d.get('reason', '')\n"
    "    except Exception:\n"
    "        return '', ''\n"
)
if "def _safe_bio_type" not in src:
    src = src.replace(
        "from bio_type import detect_bio_type\n",
        "from bio_type import detect_bio_type\n" + helper,
        1,
    )

# إزالة الفواصل المكررة
while ",," in src:
    src = src.replace(",,", ",")

# حقن bio_type و bio_reason في الـ JSON لو موجود marker
marker = '"raw": out.strip()[-1200:],'
if marker in src and '"bio_type"' not in src:
    src = src.replace(
        marker,
        marker
        + '\n        "bio_type": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[0],'
        + '\n        "bio_reason": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[1],',
        1,
    )

# إظهار الشارة في الكارت جنب نسبة ACGTN
kv = '<div class="kv"><b>نسبة ACGTN</b>'
if kv in src and "d.bio_type" not in src:
    add_kv = (
        '<div class="kv"><b>نوع المحتوى</b><span>${esc(d.bio_type || "-")}</span></div>'
        '<div class="kv"><b>السبب</b><span>${esc(d.bio_reason || "-")}</span></div>'
    )
    src = src.replace(kv, add_kv + kv, 1)

ast.parse(src)
p.write_bytes(src.encode("utf-8"))
print("BOM_CLEAN_OK")