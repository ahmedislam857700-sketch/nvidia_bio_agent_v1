from pathlib import Path
import ast

p = Path(r"C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py")
src = p.read_text(encoding="utf-8", errors="replace")

if "import os\n" not in src and "import os\r\n" not in src:
    src = "import os\n" + src

ast.parse(src)
p.write_text(src, encoding="utf-8")
print("OS_OK")