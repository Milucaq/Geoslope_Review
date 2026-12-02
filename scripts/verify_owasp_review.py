"""Validate completeness of the OWASP review, not security compliance."""
import re
from pathlib import Path


def main():
    """Require each category exactly once with control and pending verification."""
    path = Path(__file__).resolve().parents[1] / "docs/security/OWASP_TOP10_2025.md"
    rows = re.findall(r"^\| (A\d{2}):2025 \| (.+?) \| (.+?) \| (.+?) \|$", path.read_text(encoding="utf-8"), re.M)
    expected = [f"A{i:02d}" for i in range(1, 11)]
    if sorted(row[0] for row in rows) != expected:
        raise SystemExit("OWASP matrix must contain A01–A10 exactly once.")
    if any(not all(field.strip() for field in row[1:]) for row in rows):
        raise SystemExit("OWASP matrix contains empty fields.")
    print("OWASP matrix: 10/10 categories documented; not a compliance certification.")


if __name__ == "__main__":
    main()
