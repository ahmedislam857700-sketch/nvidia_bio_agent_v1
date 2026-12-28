from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

# 1) إزالة الفواصل المكررة اللي سببت SyntaxError عند السطر 353
while ",," in src:
    src = src.replace(",,", ",")

# 2) عمل نسخة احتياطية نظيفة مرة واحدة لو مش موجودة
bak = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.clean.bak.py")
if not bak.exists():
    bak.write_text(src, encoding="utf-8")

# 3) التأكد من وجود استيراد bio_type مرة واحدة
src = src.replace("from bio_type import detect_bio_type\n", "")
src = "from bio_type import detect_bio_type\n" + src

# 4) إضافة دالة مساعدة آمنة لو مش موجودة
helper = (
    "def _safe_bio_type(txt):\n"
    "    try:\n"
    "        d = detect_bio_type(txt or '')\n"
    "        return d.get('type', ''), d.get('reason', '')\n"
    "    except Exception:\n"
    "        return '', ''\n"
)
if "def _safe_bio_type" not in src:
    src = src.replace("from bio_type import detect_bio_type\n", "from bio_type import detect_bio_type\n" + helper, 1)

# 5) حقن bio_type و bio_reason قبل إغلاق القاموس في run_predict (بطريقة آمنة)
marker = '"raw": out.strip()[-1200:],'
if marker in src and '"bio_type"' not in src:
    src = src.replace(
        marker,
        marker + '\n        "bio_type": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[0],\n'
                 '        "bio_reason": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[1],',
        1,
    )

# 6) إظهار الشارة في واجهة الـ JS جنب نسبة ACGTN
kv = '<div class="kv"><b>نسبة ACGTN</b>'
if kv in src and "d.bio_type" not in src:
    add_kv = (
        '<div class="kv"><b>نوع المحتوى</b><span>${esc(d.bio_type || "-")}</span></div>'
        '<div class="kv"><b>السبب</b><span>${esc(d.bio_reason || "-")}</span></div>'
    )
    src = src.replace(kv, add_kv + kv, 1)

ast.parse(src)
p.write_text(src, encoding="utf-8")
print("CLEAN_PATCH_OK")