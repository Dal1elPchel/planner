"""Reject sensitive tracked files and common credential formats without printing values."""

import re
import subprocess
from pathlib import Path

patterns = re.compile(
    rb"-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----"
    rb"|(?<![0-9])[0-9]{6,12}:[A-Za-z0-9_-]{33,}"
    rb"|(?:gh[pousr]_|github_pat_)[a-zA-Z0-9_]{32,}"
)
failed = False
for filename in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0"):
    path = Path(filename)
    if not filename or not path.is_file():
        continue
    if (
        (path.name.startswith(".env") and not path.name.endswith(".example"))
        or path.suffix in {".dump", ".pem", ".key", ".p12"}
        or patterns.search(path.read_bytes())
    ):
        print("Review possible secret in", path)
        failed = True
raise SystemExit(int(failed))
