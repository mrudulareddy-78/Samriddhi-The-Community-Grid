"""End-to-end UI test of the demo lifecycle through the real browser forms.
resident reports (with photo + AI preview) -> admin stamps -> admin assigns -> vendor accepts ->
vendor posts progress -> vendor resolves with photo -> admin approves -> resident sees Closed ->
auditor verifies chain. Saves screenshots for the report.
Usage: python tests/ui/e2e_lifecycle.py [base_url] [screenshot_dir]
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
ROOT = Path(__file__).resolve().parents[2]
IMG = ROOT / "sample_images" / "water_leakage_sample.jpg"
AFTER = ROOT / "sample_images" / "water_leakage_fixed_sample.jpg"
errors = []


def login(b, email):
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    ctx.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='.toasts{display:none!important}';document.head.appendChild(s)})")
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{BASE}/#/login")
    pg.fill("input[name=email]", email)
    pg.fill("input[name=password]", "Demo@123")
    pg.click("form#f button.btn-primary")
    pg.wait_for_selector(".shell")
    return ctx, pg


def do_action(pg, label, fill=None, files=None, select=None):
    pg.click(f".actions-bar button:has-text('{label}')")
    m = pg.locator(".modal")
    expect(m).to_be_visible()
    for name, val in (select or {}).items():
        m.locator(f"select[name={name}]").select_option(val)
    if fill:
        m.locator("textarea[name=comment]").fill(fill)
    if files:
        m.locator("input[type=file]").set_input_files(files)
    m.locator(".modal-f .btn").last.click()
    expect(pg.locator(".modal")).to_have_count(0, timeout=15000)
    pg.wait_for_timeout(600)


def status(pg):
    return pg.locator(".inc-head .top .badge").first.inner_text()


with sync_playwright() as p:
    b = p.chromium.launch()
    # 1. resident reports
    ctx, pg = login(b, "ananya.resident@samriddhi.demo")
    pg.goto(f"{BASE}/#/incidents/new")
    pg.fill("input[name=title]", "Water leaking from overhead pipe in C-block lobby")
    pg.select_option("select[name=category]", "water_leakage")
    pg.fill("input[name=location]", "C-block ground floor lobby")
    pg.fill("textarea[name=description]", "Water is continuously dripping from the overhead pipe joint near the C-block lobby; "
                                          "the floor is wet and slippery.")
    pg.locator("#fp input[type=file]").set_input_files(str(IMG))
    pg.click("#analyze")
    pg.wait_for_selector(".ai-panel .ai-method")
    pg.screenshot(path=str(OUT / "e2e_01_resident_ai_preview.png"), full_page=True)
    pg.click("#submit")
    pg.wait_for_url(re.compile(r".*#/incidents/\d+$"))
    pg.wait_for_selector(".inc-head")
    iid = pg.url.rsplit("/", 1)[-1]
    assert status(pg) == "Under Review", status(pg)
    pg.screenshot(path=str(OUT / "e2e_02_resident_submitted.png"), full_page=True)
    ctx.close()

    # 2. admin stamps and assigns
    ctx, pg = login(b, "admin.greenmeadows@samriddhi.demo")
    pg.goto(f"{BASE}/#/queue")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / "e2e_03_admin_queue.png"))
    pg.goto(f"{BASE}/#/incidents/{iid}")
    pg.wait_for_selector(".inc-head")
    pg.click(".actions-bar button:has-text('Verify & Stamp')")
    pg.wait_for_selector(".modal")
    pg.screenshot(path=str(OUT / "e2e_04_admin_stamp_modal.png"))
    pg.locator(".modal textarea[name=comment]").fill("Photo matches description; verified by security supervisor.")
    pg.locator(".modal-f .btn").last.click()
    expect(pg.locator(".modal")).to_have_count(0, timeout=15000)
    assert status(pg) == "Verified", status(pg)
    do_action(pg, "Assign Vendor", fill="Please attend today.")
    assert status(pg) == "Assigned", status(pg)
    pg.screenshot(path=str(OUT / "e2e_05_admin_assigned_sla.png"), full_page=True)
    ctx.close()

    # 3. vendor accepts, updates, resolves
    ctx, pg = login(b, "aquafix@samriddhi.demo")
    pg.goto(f"{BASE}/#/vendor")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / "e2e_06_vendor_portal.png"))
    pg.goto(f"{BASE}/#/incidents/{iid}")
    pg.wait_for_selector(".inc-head")
    do_action(pg, "Accept Assignment", fill="Plumber will visit by 4 pm.")
    assert status(pg) == "Accepted"
    do_action(pg, "Post Progress Update", fill="Corroded joint found; replacing section of pipe.")
    assert status(pg) == "In Progress"
    do_action(pg, "Submit Resolution", fill="Pipe section replaced and pressure tested; no leak.", files=str(AFTER))
    assert status(pg) == "Resolved"
    pg.screenshot(path=str(OUT / "e2e_07_vendor_resolved.png"), full_page=True)
    ctx.close()

    # 4. admin approves
    ctx, pg = login(b, "admin.greenmeadows@samriddhi.demo")
    pg.goto(f"{BASE}/#/incidents/{iid}")
    pg.wait_for_selector(".inc-head")
    do_action(pg, "Approve Resolution & Close", fill="Checked on site – dry.")
    assert status(pg) == "Closed"
    pg.screenshot(path=str(OUT / "e2e_08_admin_closed_timeline.png"), full_page=True)
    ctx.close()

    # 5. resident sees closed; auditor verifies
    ctx, pg = login(b, "ananya.resident@samriddhi.demo")
    pg.goto(f"{BASE}/#/incidents/{iid}")
    pg.wait_for_selector(".inc-head")
    assert status(pg) == "Closed"
    assert pg.locator(".actions-bar button:has-text('Reopen Incident')").count() == 1
    ctx.close()
    ctx, pg = login(b, "auditor@samriddhi.demo")
    pg.goto(f"{BASE}/#/audit")
    pg.wait_for_selector(".verify-box.ok")
    pg.screenshot(path=str(OUT / "e2e_09_auditor_verified.png"))
    ctx.close()
    b.close()

print("E2E LIFECYCLE PASSED" if not errors else "JS ERRORS: " + "; ".join(errors))
