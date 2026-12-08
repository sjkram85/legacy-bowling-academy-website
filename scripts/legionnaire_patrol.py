"""Legacy Bowling Academy Site Legionnaire — Layer 2 Live Perimeter, CMS & TLS Patrol.

Verifies production site availability, custom domain & www routing, static assets,
Timeless Centurion / Magister live CMS & CORS headers, and TLS certificate expiry —
reporting results cleanly to Timeless Centurion.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import socket
import ssl
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import centurion_client  # noqa: E402

SITE_URL = "https://legacybowlingacademy.com"
WWW_URL = "https://www.legacybowlingacademy.com"
CENTURION_API = "https://timeless.legacycomputingservices.com"
MIN_CERT_DAYS = 14


def _fetch(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 15,
) -> tuple[int, dict[str, str], str]:
    req_headers = {"User-Agent": "LegacyBowlingAcademyLegionnairePatrol/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            text = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), hdrs, text
    except urllib.error.HTTPError as err:
        hdrs = {k.lower(): v for k, v in err.headers.items()}
        text = err.read().decode("utf-8", errors="replace") if err.fp else ""
        return int(err.code), hdrs, text


def check_tls_days_remaining(hostname: str = "legacybowlingacademy.com", port: int = 443) -> int:
    ctx = ssl.create_default_context()
    with socket.create_connection((hostname, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
            cert = ssock.getpeercert()
    not_after = cert.get("notAfter")
    if not not_after:
        raise RuntimeError("Missing certificate notAfter field")
    exp = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=datetime.timezone.utc)
    return int((exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)


def main() -> int:
    failures: list[str] = []
    subsystems: dict[str, str] = {}

    # 1. Production root
    try:
        st_root, _, body_root = _fetch(f"{SITE_URL}/")
        root_ok = (
            st_root == 200
            and "Legacy Bowling Academy" in body_root
            and "Part of the Legacy Brand Family" in body_root
        )
    except Exception as exc:
        st_root, root_ok = 0, False
        failures.append(f"{SITE_URL}/ error: {exc}")
    subsystems["main_site"] = "ok" if root_ok else "fail"
    print(f"[{'PASS' if root_ok else 'FAIL'}] {SITE_URL}/ -> HTTP {st_root}")
    if not root_ok and not any("error:" in f for f in failures):
        failures.append(f"{SITE_URL}/ failed content/status check (HTTP {st_root})")

    # 2. www alias
    try:
        st_www, _, _ = _fetch(f"{WWW_URL}/")
        www_ok = st_www == 200
    except Exception as exc:
        st_www, www_ok = 0, False
        failures.append(f"{WWW_URL}/ error: {exc}")
    subsystems["www_domain"] = "ok" if www_ok else "fail"
    print(f"[{'PASS' if www_ok else 'FAIL'}] {WWW_URL}/ -> HTTP {st_www}")
    if not www_ok and st_www:
        failures.append(f"{WWW_URL}/ returned HTTP {st_www}")

    # 3. Core static assets & SEO files
    asset_paths = (
        "/assets/legacy-umbrella-shield.png",
        "/assets/lba-emblem.png",
        "/assets/og-image.jpg",
        "/robots.txt",
        "/sitemap.xml",
    )
    assets_ok = True
    for ap in asset_paths:
        try:
            st_a, _, _ = _fetch(f"{SITE_URL}{ap}")
            ok_a = st_a == 200
        except Exception as exc:
            st_a, ok_a = 0, False
            failures.append(f"{ap} error: {exc}")
        if not ok_a:
            assets_ok = False
            if st_a:
                failures.append(f"{ap} returned HTTP {st_a}")
        print(f"[{'PASS' if ok_a else 'FAIL'}] Asset {ap} -> HTTP {st_a}")
    subsystems["assets"] = "ok" if assets_ok else "fail"

    # 4. Magister Live CMS & CORS check
    try:
        st_cms, hdr_cms, body_cms = _fetch(
            f"{CENTURION_API}/api/public/academy/site",
            headers={"Origin": SITE_URL},
        )
        cms_json = json.loads(body_cms) if body_cms else {}
        acao = hdr_cms.get("access-control-allow-origin", "")
        cms_ok = st_cms == 200 and cms_json.get("ok") is True and acao == SITE_URL
    except Exception as exc:
        st_cms, acao, cms_ok = 0, "", False
        failures.append(f"Magister CMS API error: {exc}")
    subsystems["magister_cms"] = "ok" if cms_ok else "fail"
    print(f"[{'PASS' if cms_ok else 'FAIL'}] Magister CMS + CORS -> HTTP {st_cms}, ACAO={acao}")
    if not cms_ok and st_cms:
        failures.append(f"Magister CMS/CORS failed (HTTP {st_cms}, ACAO={acao})")

    # 5. TLS certificate expiry
    days_left: int | None = None
    try:
        days_left = check_tls_days_remaining("legacybowlingacademy.com")
        tls_ok = days_left >= MIN_CERT_DAYS
        print(f"[{'PASS' if tls_ok else 'FAIL'}] TLS certificate days remaining: {days_left}d")
        if not tls_ok:
            failures.append(f"TLS cert expires in {days_left}d (< {MIN_CERT_DAYS}d)")
    except Exception as exc:
        tls_ok = False
        print(f"[FAIL] TLS cert check: {exc}")
        failures.append(f"TLS check error: {exc}")
    subsystems["tls"] = "ok" if tls_ok else "fail"

    if failures:
        centurion_client.report_incident(
            title=f"Legacy Bowling Academy Patrol Alert ({len(failures)} check(s))",
            source_layer="night_watch",
            category="patrol_failure",
            severity="high",
            detail="\n".join(failures),
            dedup_key="lba-night-watch-patrol",
            remediation_tier="tier2_pr_ci",
        )
        centurion_client.send_heartbeat(
            patrol_status="fail",
            tls_days_remaining=days_left,
            cve_count=0,
            patrol_summary="; ".join(failures[:3]),
            subsystems=subsystems,
        )
        print("\nLegacy Bowling Academy Legionnaire Patrol Failures:")
        for item in failures:
            print(f"  - {item}")
        return 1

    centurion_client.send_heartbeat(
        patrol_status="pass",
        tls_days_remaining=days_left,
        cve_count=0,
        patrol_summary=f"Main site, assets, Magister CMS/CORS & TLS OK ({days_left}d remaining)",
        subsystems=subsystems,
        auto_resolve_layers=["night_watch"],
        verification_note=f"Night Watch patrol passed all 5 checks ({days_left}d TLS)",
    )
    print("\nLEGACY BOWLING ACADEMY SITE LEGIONNAIRE PATROL: ALL CLEAR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
