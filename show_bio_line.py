from pathlib import Path
import ast, re

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

# شيل أي حقن قديم عملناه
src = re.sub(r'\n\s*\+\s*_bio_badge_html\([^\n]*\)', '', src)
src = re.sub(r'\ndef _bio_badge_html[\s\S]*?\n(?=\S)', '\n', src)

# دالة واضحة تحسب النوع من النص المدخل
helper = '''
def _bio_content_label(raw_text: str) -> str:
    info = detect_bio_type(raw_text or "")
    t = info.get("type", "غير محدد")
    r = info.get("reason", "")
    return f"نوع المحتوى البيولوجي: {t}" + (f" — {r}" if r else "")
'''
if "from bio_type import detect_bio_type" not in src:
    src = "from bio_type import detect_bio_type\n" + src
if "def _bio_content_label" not in src:
    src = src.replace("from bio_type import detect_bio_type\n", "from bio_type import detect_bio_type\n" + helper, 1)

# حقن السطر مباشرة قبل إغلاق div النتيجة أو بعد سطر النتيجة في HTML
lines = src.splitlines(keepends=True)
patched = False
for i, ln in enumerate(lines):
    if "Top-3" in ln and ("class=" in ln or "meta" in ln or "result" in ln or "card" in ln):
        indent = re.match(r"\s*", ln).group(0)
        lines.insert(i + 1, f'{indent}# bio-type-line\n')
        patched = True
        break

# الأضمن: نضيف سطر واضح في دالة/نقطة بناء HTML للنتيجة إن وجد متغير نص الإدخال
joined = "".join(lines)
target_patterns = [
    (r'(f?"""[\s\S]*?Top-3[\s\S]*?)(</div>)', r'\1<div class="meta">{\_bio_content_label(text)}</div>\2'),
]

# لو الملف بيستخدم FastAPI/Gradio أو HTML string، نطبع أول سطر فيه predict أو Top-3 عشان نعرف بالظبط
ast.parse(joined)
p.write_text(joined, encoding="utf-8")

for idx, ln in enumerate(joined.splitlines(), 1):
    if any(k in ln for k in ["Top-3", "ACGTN", "نسخ التقرير", "result_html", "HTMLResponse", "def "]):
        if idx > 200:
            print(f"{idx}: {ln[:120]}")