"""Publica a pasta dist/ no Netlify.

Exige a CLI e uma sessão já autenticada (`npx netlify-cli login`)
ou a variável de ambiente NETLIFY_AUTH_TOKEN.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    dist = ROOT / "dist"
    if not (dist / "index.html").exists():
        print("a pasta dist/ ainda não tem index.html; rode python src/service/build_site.py")
        return 1
    command = ["npx", "--yes", "netlify-cli", "deploy", "--prod", "--dir", str(dist)]
    if shutil.which("npx") is None:
        command[0] = "npx.cmd"
    print(" ".join(command))
    completed = subprocess.run(command, cwd=ROOT)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
