from pathlib import Path
import ast, re

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

# تأكد من وجود استيراد bio_type مرة واحدة
src = src.replace("from bio_type import detect_bio_type\n", "")
src = "from bio_type import detect_bio_type\n" + src

# أضف دالة مساعدة آمنة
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

# حقن bio_type و bio_reason داخل أول قاموس return في run_predict
m = re.search(r"def run_predict\([\s\S]*?\n    return \{", src)
if m and '"bio_type"' not in src[m.start():m.end()+600]:
    pos = m.end()
    inject = (
        "\n        '_bt_type', '_bt_reason' if False else None,\n"
    )
    # نستخدم متغير محلي قبل return
    before = src[:m.end() - len("return {")]
    after = src[m.end() - len("return {"):]
    prep = "bt_t, bt_r = _safe_bio_type(text if 'text' in locals() else (raw_text if 'raw_text' in locals() else ''))\n    "
    src = before + prep + after
    end_brace = src.find("\n    }", src.find("return {", m.start()))
    if end_brace != -1 and '"bio_type"' not in src[m.start():end_brace]:
        src = src[:end_brace] + ',\n        "bio_type": bt_t,\n        "bio_reason": bt_r' + src[end_brace:]

# إظهار الشارة في واجهة الـ JS جنب نسبة ACGTN
kv = '<div class="kv"><b>نسبة ACGTN</b>'
if kv in src and "d.bio_type" not in src:
    add_kv = (
        '<div class="kv"><b>نوع المحتوى</b><span>${esc(d.bio_type || "-")}</span></div>'
        '<div class="kv"><b>السبب</b><span>${esc(d.bio_reason || "-")}</span></div>'
    )
    src = src.replace(kv, add_kv + kv, 1)

ast.parse(src)
p.write_text(src, encoding="utf-8")
print("OK_FIXED")