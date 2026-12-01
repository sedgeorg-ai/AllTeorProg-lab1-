"""Выполняет ноутбук сверху вниз и сохраняет выводы ячеек."""
import contextlib
import io
import json
import os
from pathlib import Path


project_dir = Path(__file__).resolve().parent
os.chdir(project_dir)
path = project_dir / "pract2_solved.ipynb"
notebook = json.loads(path.read_text(encoding="utf-8"))
scope = {"__name__": "__main__"}
number = 0
for cell in notebook["cells"]:
    if cell["cell_type"] != "code":
        continue
    number += 1
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exec(compile("".join(cell["source"]), f"Ячейка {number}", "exec"), scope)
    cell["execution_count"] = number
    cell["outputs"] = [{
        "output_type": "stream", "name": "stdout",
        "text": output.getvalue().splitlines(keepends=True),
    }] if output.getvalue() else []
    if output.getvalue():
        print(output.getvalue(), end="")
    print(f"Ячейка {number}: OK")
path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
