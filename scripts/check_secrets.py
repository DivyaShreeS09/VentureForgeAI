"""Scan Git candidate text without opening private environment files or printing matches."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "Google key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "GitHub token": re.compile(
        r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})"
    ),
    "OpenAI token": re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{40,}"),
    "AWS key": re.compile(r"AKIA[0-9A-Z]{16}"),
}


def main():
    names = subprocess.check_output(
        [
            "git",
            "-c",
            f"safe.directory={ROOT.as_posix()}",
            "-C",
            str(ROOT),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
        ],
        text=True,
    ).splitlines()
    findings = []
    for name in sorted(set(names)):
        path = Path(name)
        if path.name.startswith(".env") and path.name != ".env.example":
            findings.append(
                (name, "private environment file listed by Git; not opened")
            )
            continue
        file = ROOT / path
        if not file.is_file() or file.suffix.lower() in {
            ".jpg",
            ".png",
            ".webp",
            ".joblib",
        }:
            continue
        raw = file.read_bytes()
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                continue
        for label, pattern in PATTERNS.items():
            if pattern.search(text):
                findings.append((name, label))
    for name, label in findings:
        print(f"{name}: {label}")
    print(f"Checked {len(set(names))} Git candidates; {len(findings)} findings.")
    return bool(findings)


if __name__ == "__main__":
    raise SystemExit(main())
