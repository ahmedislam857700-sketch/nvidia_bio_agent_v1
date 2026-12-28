from pathlib import Path
import ast

proj = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1")
p = proj / "app_ui.py"
bak = proj / "app_ui.clean.bak.py"
bak2 = proj / "app_ui.bak.py"

if bak.exists():
    src = bak.read_text(encoding="utf-8", errors="replace")
elif bak2.exists():
    src = bak2.read_text(encoding="utf-8", errors="replace")
else:
    src = p.read_text(encoding="utf-8", errors="replace")

src = src.replace("\ufeff", "")
header = "import os\nfrom pathlib import Path\nfrom bio_type import detect_bio_type\n"
for line in ("import os", "from pathlib import Path", "from bio_type import detect_bio_type"):
    src = src.replace(line + "\r\n", "").replace(line + "\n", "")

src = header + src
ast.parse(src)
p.write_text(src, encoding="utf-8")
print("RESTORED_CLEAN_OK")