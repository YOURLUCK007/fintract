"""Optional isolated browser smoke test. Install Playwright + Chromium first."""
import os
import threading
import time
import sys
import tempfile
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["DATABASE_URL"] = "sqlite:///" + (Path(tmp)/"test.db").as_posix()
        os.environ["FRONTEND_DIR"] = str(root/"static")
        server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1", port=8000,
                                              log_level="error", access_log=False))
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(400):
            if server.started:
                break
            time.sleep(.1)
        assert server.started
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("response",lambda r: print(r.status,r.url[:85],flush=True) if r.status>=400 else None)
            page.goto("http://127.0.0.1:8000/", wait_until="domcontentloaded")
            try:
                page.click("#watchDemo")
                page.click("#editIncome")
                page.fill("#sourceForm [name=source]", "Tutoring")
                page.fill("#sourceForm [name=amount]", "123.45")
                page.click("#sourceForm button")
                page.wait_for_selector("[data-remove]")
                page.click("#ledgerClose")
                page.click(".nav-item[data-view=budget]")
                page.locator("#limits input").first.fill("1200.50")
                page.locator("#limits button").first.click()
                page.wait_for_selector("#limits span:has-text('left'), #limits .over")
                page.click(".nav-item[data-view=forecast]")
                page.wait_for_selector("#accuracy:not(:empty)")
                page.click(".nav-item[data-view=expenses]")
                page.click("#bankOpen")
                page.set_input_files("#bankFile",dict(name="bank.csv",mimeType="text/csv",
                    buffer=b"Date,Narration,Debit,Credit\n01/01/2024,Lunch,20,"))
                page.click("#confirmBank")
                page.wait_for_selector("#ledgerDialog",state="hidden")
                assert not errors, errors
                print("Browser smoke passed")
            finally:
                print(errors, page.locator("body").inner_text()[-300:])
                browser.close()
                server.should_exit = True


if __name__ == "__main__":
    main()
