"""Legacy Bowling Academy Site Legionnaire — Layer 1 Static Security & Brand Gatekeeper.

Zero third-party dependencies beyond Python stdlib.
Checks:
1. Python syntax (`py_compile`) across `scripts/*.py`.
2. Hardcoded secret/credential scan across HTML, JS, CSS, Python, YAML, and JSON files.
3. Frontend XSS & unsafe sink scan (`eval(`, `new Function(`, `document.write(`, `javascript:` URIs).
4. Local asset integrity (`assets/...` links in `index.html` exist on disk).
5. Brand & security invariants (`CNAME`, Legacy Brand Family shield, Magister CMS endpoints, `rel="noopener"`).
"""

from __future__ import annotations

import pathlib
import py_compile
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Live Stripe secret key", re.compile(r"sk_" + r"live_[0-9A-Za-z]{16,}")),
    ("Live Stripe webhook secret", re.compile(r"whsec_" + r"[0-9A-Za-z]{20,}")),
    ("Google/Gemini API key", re.compile(r"AIza" + r"[0-9A-Za-z\-_]{30,}")),
    ("Brevo API key", re.compile(r"xkeysib-" + r"[0-9a-fA-F]{20,}")),
    ("GitHub PAT", re.compile(r"ghp_" + r"[0-9A-Za-z]{30,}")),
    ("Centurion bearer token", re.compile(r"cent_" + r"[0-9a-fA-F]{24,}")),
    ("AWS Access Key ID", re.compile(r"AKIA" + r"[0-9A-Z]{16}")),
    ("Private Key PEM header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def check_py_compile() -> list[str]:
    """Compile all Python files under scripts/ to verify syntax."""
    errs: list[str] = []
    scripts_dir = ROOT / "scripts"
    if not scripts_dir.exists():
        return ["Missing scripts/ directory"]
    for p in sorted(scripts_dir.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        try:
            py_compile.compile(str(p), doraise=True)
        except py_compile.PyCompileError as exc:
            errs.append(f"{p.relative_to(ROOT)}: {exc}")
    return errs


def check_secrets() -> list[str]:
    """Scan web and config files for accidental credential patterns."""
    errs: list[str] = []
    exts = {".html", ".js", ".css", ".py", ".yml", ".yaml", ".json"}
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts or ".git" in p.parts:
            continue
        if p.suffix.lower() not in exts:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(text.splitlines(), start=1):
            if "legionnaire-ok" in line:
                continue
            low = line.lower()
            if "example" in low or "dummy" in low or "placeholder" in low:
                continue
            for label, rx in _SECRET_PATTERNS:
                if rx.search(line):
                    errs.append(f"{p.relative_to(ROOT)}:{idx} possible {label}")
    return errs


def check_xss_and_sinks() -> list[str]:
    """Scan index.html and any .js files for unsafe dynamic execution or javascript: URIs."""
    errs: list[str] = []
    targets: list[pathlib.Path] = []
    idx_p = ROOT / "index.html"
    if idx_p.exists():
        targets.append(idx_p)
    else:
        errs.append("Missing required file: index.html")
    for p in sorted(ROOT.rglob("*.js")):
        if ".git" in p.parts or "node_modules" in p.parts:
            continue
        targets.append(p)

    for p in targets:
        src = p.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(src.splitlines(), start=1):
            if "legionnaire-ok" in line:
                continue
            if re.search(r"(?<![.\w])eval\s*\(", line):
                errs.append(f"{p.relative_to(ROOT)}:{idx} unsafe eval()")
            if re.search(r"\bnew\s+Function\s*\(", line):
                errs.append(f"{p.relative_to(ROOT)}:{idx} unsafe new Function()")
            if re.search(r"(?<![.\w])document\.write\s*\(", line):
                errs.append(f"{p.relative_to(ROOT)}:{idx} unsafe document.write()")
            if re.search(r"""["']javascript:""", line, re.IGNORECASE):
                errs.append(f"{p.relative_to(ROOT)}:{idx} javascript: URI literal")
    return errs


def check_local_assets() -> list[str]:
    """Verify every assets/... path referenced in index.html exists on disk."""
    errs: list[str] = []
    idx_p = ROOT / "index.html"
    if not idx_p.exists():
        return ["Missing index.html"]
    txt = idx_p.read_text(encoding="utf-8", errors="replace")
    asset_rx = re.compile(r"""["'](assets/[a-zA-Z0-9_./-]+?)(?:\?[^"']*)?["']""")
    seen: set[str] = set()
    for m in asset_rx.finditer(txt):
        ref = m.group(1)
        if ref in seen:
            continue
        seen.add(ref)
        target = ROOT / ref
        if not target.is_file():
            errs.append(f"Missing local asset referenced in index.html: {ref}")
    return errs


def check_brand_and_security_invariants() -> list[str]:
    """Verify CNAME, Legacy Brand Family lockup, Magister CMS hooks, and safe target=_blank links."""
    errs: list[str] = []
    cname_p = ROOT / "CNAME"
    if not cname_p.exists() or cname_p.read_text(encoding="utf-8").strip() != "legacybowlingacademy.com":
        errs.append("CNAME file missing or does not equal 'legacybowlingacademy.com'")

    idx_p = ROOT / "index.html"
    if not idx_p.exists():
        return errs + ["Missing index.html"]
    idx = idx_p.read_text(encoding="utf-8", errors="replace")

    required_tokens = [
        "assets/legacy-umbrella-shield.png",
        "Part of the Legacy Brand Family",
        "https://timeless.legacycomputingservices.com/api/public/academy",
        "https://timeless.legacycomputingservices.com/api/public/academy/site",
    ]
    for tok in required_tokens:
        if tok not in idx:
            errs.append(f"index.html missing required invariant: {tok}")

    for m in re.finditer(r"""<a\b[^>]*target\s*=\s*["']_blank["'][^>]*>""", idx, re.IGNORECASE | re.DOTALL):
        tag = m.group(0)
        if not re.search(r"""rel\s*=\s*["'][^"']*noopener""", tag, re.IGNORECASE):
            errs.append(f'target="_blank" link missing rel="noopener": {tag[:90]}')

    return errs


def main() -> int:
    failures: list[str] = []

    py_errs = check_py_compile()
    print(f"[{'PASS' if not py_errs else 'FAIL'}] Python compile check")
    failures.extend(py_errs)

    sec_errs = check_secrets()
    print(f"[{'PASS' if not sec_errs else 'FAIL'}] Credential / secret scan")
    failures.extend(sec_errs)

    xss_errs = check_xss_and_sinks()
    print(f"[{'PASS' if not xss_errs else 'FAIL'}] Frontend XSS & unsafe sink scan")
    failures.extend(xss_errs)

    asset_errs = check_local_assets()
    print(f"[{'PASS' if not asset_errs else 'FAIL'}] Local asset integrity check")
    failures.extend(asset_errs)

    inv_errs = check_brand_and_security_invariants()
    print(f"[{'PASS' if not inv_errs else 'FAIL'}] CNAME, Legacy Brand Family, Magister CMS & noopener invariants")
    failures.extend(inv_errs)

    if failures:
        print("\nLegacy Bowling Academy Legionnaire Gatekeeper Findings:")
        for item in failures:
            print(f"  - {item}")
        return 1

    print("\nLEGACY BOWLING ACADEMY SITE LEGIONNAIRE GATEKEEPER: ALL CLEAR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
