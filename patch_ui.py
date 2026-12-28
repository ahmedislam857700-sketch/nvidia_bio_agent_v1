from pathlib import Path

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
s = p.read_text(encoding="utf-8", errors="replace")

# ضمان استيراد detect_bio_type مرة واحدة في الأعلى
s = s.replace("from bio_type import detect_bio_type\n", "")
s = "from bio_type import detect_bio_type\n" + s

# حقن عرض نوع المحتوى البيولوجي داخل الكارت إذا لم يكن موجودًا
if "bio_type_html" not in s and "Top-3" in s:
    idx = s.find("Top-3")
    line_end = s.find("\n", idx)
    inject = (
        '\n    bio_info = detect_bio_type(raw_text if "raw_text" in locals() else "")\n'
        '    bio_type_html = f\'<div class="meta">نوع المحتوى البيولوجي: {bio_info["type"]} ({bio_info["reason"]})</div>\'\n'
    )
    s = s[:line_end] + inject + s[line_end:]

p.write_text(s, encoding="utf-8")
print("PATCH_OK")