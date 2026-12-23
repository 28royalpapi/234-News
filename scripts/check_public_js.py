from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

PUBLIC_DIR = Path(__file__).resolve().parents[1] / "app" / "static" / "public"
SCRIPT_PATTERN = re.compile(r"<script(?:\\s[^>]*)?>([\\s\\S]*?)</script>", re.IGNORECASE)


def main() -> int:
    html_files = sorted(PUBLIC_DIR.glob("*.html"))
    if not html_files:
        raise SystemExit("No public HTML pages found")
    checked = 0
    with tempfile.TemporaryDirectory(prefix="234-public-js-") as temp_dir:
        for html_file in html_files:
            source = html_file.read_text(encoding="utf-8")
            for index, script in enumerate(SCRIPT_PATTERN.findall(source)):
                if not script.strip():
                    continue
                script_path = Path(temp_dir) / f"{html_file.stem}-{index}.js"
                script_path.write_text(script, encoding="utf-8")
                result = subprocess.run(
                    ["node", "--check", str(script_path)],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if result.returncode:
                    raise SystemExit(
                        f"JavaScript syntax error in {html_file.name} script {index}:\\n"
                        f"{result.stdout}{result.stderr}"
                    )
                checked += 1
    print(f"Validated {checked} inline JavaScript blocks across {len(html_files)} public pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
