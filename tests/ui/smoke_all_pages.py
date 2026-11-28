"""Browser smoke test: log in as every role, open every page in its navigation, collect JS errors,
and save screenshots. Requires: pip install playwright && playwright install chromium; server running.
Usage: python tests/ui/smoke_all_pages.py [base_url] [screenshot_dir]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
PW = "Demo@123"
ROLES = {
    "resident": ("ananya.resident@samriddhi.demo", ["dashboard", "incidents", "incidents/new", "notifications", "profile", "architecture"]),
    "rwa_admin": ("admin.greenmeadows@samriddhi.demo", ["dashboard", "queue", "incidents", "sla", "vendors", "communities", "compliance",
                                                         "insurance", "audit", "ledger", "reports"]),
    "pmc": ("pmc@samriddhi.demo", ["portfolio", "dashboard", "incidents", "sla", "vendors", "communities", "compliance", "audit"]),
    "vendor": ("liftcare@samriddhi.demo", ["vendor", "incidents", "sla"]),
    "auditor": ("auditor@samriddhi.demo", ["audit", "ledger", "incidents", "compliance", "dashboard", "portfolio", "insurance", "reports"]),
    "insurer": ("insurer@samriddhi.demo", ["insurance", "incidents", "compliance"]),
}

errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pub = b.new_page(viewport={"width": 1440, "height": 900})
    for path, name in (("", "00_landing"), ("login", "00_login")):
        pub.goto(f"{BASE}/#/{path}")
        pub.wait_for_timeout(1200)
        pub.screenshot(path=str(OUT / f"{name}.png"))
    pub.close()
    for role, (email, pages) in ROLES.items():
        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='.toasts{display:none!important}';document.head.appendChild(s)})")
        pg = ctx.new_page()
        pg.on("pageerror", lambda e, r=role: errors.append(f"[{r}] pageerror {e}"))
        pg.on("console", lambda m, r=role: m.type == "error" and errors.append(f"[{r}] console {m.text}"))
        pg.goto(f"{BASE}/#/login")
        pg.fill("input[name=email]", email)
        pg.fill("input[name=password]", PW)
        pg.click("form#f button.btn-primary")
        pg.wait_for_selector(".shell", timeout=15000)
        for path in pages:
            pg.goto(f"{BASE}/#/{path}")
            pg.wait_for_timeout(1300)
            if pg.locator(".alert-bad").count():
                errors.append(f"[{role}] {path}: " + pg.locator(".alert-bad").first.inner_text())
            pg.screenshot(path=str(OUT / f"{role}_{path.replace('/', '_')}.png"), full_page=False)
        # open first incident detail
        pg.goto(f"{BASE}/#/incidents")
        pg.wait_for_timeout(1200)
        first = pg.locator("[data-href^='#/incidents/']").first
        if first.count():
            first.click()
            pg.wait_for_timeout(1300)
            pg.screenshot(path=str(OUT / f"{role}_incident_detail.png"), full_page=True)
        ctx.close()
    b.close()
print("\n".join(errors) if errors else "NO ERRORS")
