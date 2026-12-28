from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

# 1) إضافة bio_type في JSON الناتج من run_predict
old_ret = "return {"
if '"bio_type"' not in src:
    target = "def run_predict("
    idx = src.find(target)
    if idx != -1:
        ret_idx = src.find("return {", idx)
        if ret_idx != -1:
            brace_end = src.find("\n}", ret_idx)
            if brace_end != -1:
                info_line = '        _bt = detect_bio_type(raw_text if "raw_text" in locals() else "")\n'
                add_keys = '        "bio_type": _bt.get("type", ""),\n        "bio_reason": _bt.get("reason", ""),\n'
                src = src[:ret_idx] + info_line + src[ret_idx:brace_end] + ",\n" + add_keys.rstrip(",\n") + src[brace_end:]

# 2) إظهار bio_type في كارت النتيجة جنب نسبة ACGTN في الواجهة
kv_target = '<div class="kv"><b>نسبة ACGTN</b>'
if kv_target in src and "bio_type" not in src[src.find(kv_target)-200:src.find(kv_target)+400]:
    badge = (
        '<div class="kv"><b>نوع المحتوى</b><span>${esc(d.bio_type || "-")}</span></div>'
        '<div class="kv"><b>السبب</b><span>${esc(d.bio_reason || "-")}</span></div>'
    )
    src = src.replace(kv_target, badge + kv_target, 1)

ast.parse(src)
p.write_text(src, encoding="utf-8")
print("UI_WIRED_OK")