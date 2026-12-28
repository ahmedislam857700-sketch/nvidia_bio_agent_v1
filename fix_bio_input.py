from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

# استبدال دالة _safe_bio_type لتقرأ النص من أي متغير متاح أو من ملف الإدخال
old_helper_start = src.find("def _safe_bio_type(")
if old_helper_start != -1:
    old_helper_end = src.find("\n\n", old_helper_start)
    if old_helper_end == -1:
        old_helper_end = src.find("\ndef ", old_helper_start + 10)
    new_helper = (
        "def _safe_bio_type(txt='', path=None):\n"
        "    try:\n"
        "        sample = txt or ''\n"
        "        if not sample and path:\n"
        "            sample = Path(path).read_text(encoding='utf-8', errors='ignore')[:4000]\n"
        "        d = detect_bio_type(sample)\n"
        "        return d.get('type', 'غير محدد'), d.get('reason', '')\n"
        "    except Exception:\n"
        "        return 'غير محدد', 'تعذر الفحص'\n"
    )
    src = src[:old_helper_start] + new_helper + src[old_helper_end:]

# تمرير text و file_path صراحة في حقن bio_type / bio_reason
old_block = (
    '"bio_type": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[0],\n'
    '        "bio_reason": _safe_bio_type(text if "text" in locals() else (raw_text if "raw_text" in locals() else ""))[1],'
)
new_block = (
    '"bio_type": _safe_bio_type(locals().get("text") or locals().get("raw_text") or "", locals().get("file_path"))[0],\n'
    '        "bio_reason": _safe_bio_type(locals().get("text") or locals().get("raw_text") or "", locals().get("file_path"))[1],'
)
if old_block in src:
    src = src.replace(old_block, new_block)

ast.parse(src)
p.write_text(src, encoding="utf-8")
print("FIXED_INPUT_OK")