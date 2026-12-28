from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
s = p.read_text(encoding="utf-8", errors="replace")

# إزالة الحقن القديم لو كان في مكان غير مناسب
s = s.replace(
    '\n    bio_info = detect_bio_type(raw_text if "raw_text" in locals() else "")\n'
    '    bio_type_html = f\'<div class="meta">نوع المحتوى البيولوجي: {bio_info["type"]} ({bio_info["reason"]})</div>\'\n',
    "\n"
)

helper = (
    '\ndef _bio_badge_html(sample_text: str) -> str:\n'
    '    info = detect_bio_type(sample_text or "")\n'
    '    return f\'<div class="meta">نوع المحتوى البيولوجي: {info["type"]} ({info["reason"]})</div>\'\n'
)
if "def _bio_badge_html" not in s:
    s = s.replace("from bio_type import detect_bio_type\n", "from bio_type import detect_bio_type\n" + helper, 1)

# ربط الشارة بأقرب مكان لـ predict_v1.py أو Top-3 في الـ HTML
target = 'predict_v1.py'
if "_bio_badge_html(" not in s and target in s:
    idx = s.find(target)
    line_end = s.find("\n", idx)
    s = s[:line_end] + '\n    + _bio_badge_html(raw_text if "raw_text" in locals() else "")' + s[line_end:]

ast.parse(s)
p.write_text(s, encoding="utf-8")
print("DONE_OK")