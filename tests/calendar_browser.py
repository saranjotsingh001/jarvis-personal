"""Exercise the downloaded Windows companion through Chrome."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import zipfile
from playwright.sync_api import sync_playwright, expect


with tempfile.TemporaryDirectory() as folder:
    with zipfile.ZipFile(Path(__file__).resolve().parents[1] / "docs/Jarvis-Desktop.zip") as archive:
        archive.extractall(folder)
    process = subprocess.Popen([sys.executable, "-u", "assistant.py"], cwd=folder,
                               stdout=subprocess.PIPE, text=True,
                               env=dict(os.environ, JARVIS_API="http://127.0.0.1:1/v1", GEMINI_API_KEY=""))
    try:
        address = process.stdout.readline().split()[-1]
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.add_init_script("window.SpeechRecognition=class {constructor(){window.testMic=this}start(){} abort(){} stop(){}}")
            page.goto(address)
            page.locator("#promptBox").fill("open calendar")
            page.get_by_text("Run task", exact=True).click()
            month = page.frame_locator("#monthView").locator("table.month")
            expect(month).to_be_visible()
            page.locator("#promptBox").fill("Explain rain")
            page.get_by_text("Run task", exact=True).click()
            expect(page.locator("#out")).to_contain_text("service is offline")
            page.locator("#voice").click()
            page.evaluate("testMic.onresult({resultIndex:0,results:[Object.assign([{transcript:'Hey Jarvis, open calendar.'}],{isFinal:true})]})")
            expect(month).to_be_visible()
            def speech(text):
                page.evaluate("(text)=>testMic.onresult({resultIndex:0,results:[Object.assign([{transcript:text}],{isFinal:true})]})", text)
            speech("key jarive open calendar")
            expect(page.locator("#heardText")).to_contain_text("key jarive")
            expect(page.locator("#promptBox")).to_have_value("open calendar")
            expect(page.locator("#out")).to_have_text("Jarvis Calendar")
            speech("unrelated conversation")
            expect(page.locator("#listenStatus")).to_contain_text("Waiting for")
            page.locator("#voice").click()
            page.locator("#talk").click()
            speech("open calender")
            expect(page.locator("#promptBox")).to_have_value("open calender")
            expect(month).to_be_visible()
            browser.close()
    finally:
        process.terminate()
        process.wait(timeout=10)
        process.stdout.close()
