"""Run the packaged desktop server with its usual port occupied and AI offline."""
import calendar
import datetime
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import zipfile


class DesktopTest(unittest.TestCase):
    def test_packaged_calendar(self):
        archive = Path(__file__).resolve().parents[1] / "docs/Jarvis-Desktop.zip"
        with tempfile.TemporaryDirectory() as folder, socket.socket() as occupied:
            with zipfile.ZipFile(archive) as files:
                files.extractall(folder)
            occupied.bind(("127.0.0.1", 8766))
            occupied.listen()
            env = dict(os.environ, JARVIS_API="http://127.0.0.1:1/v1", GEMINI_API_KEY="")
            process = subprocess.Popen([sys.executable, "-u", "assistant.py"], cwd=folder,
                                       stdout=subprocess.PIPE, text=True, env=env)
            try:
                base = process.stdout.readline().strip().split()[-1]
                self.assertNotEqual(base, "http://127.0.0.1:8766")
                with urlopen(base, timeout=10) as response:
                    page = response.read().decode()
                token = re.search("'X-Jarvis':'([^']+)'", page)[1]
                self.assertIn("monthView.src='/calendar'", page)
                def run(prompt):
                    request = Request(base + "/run", json.dumps({"prompt":prompt}).encode(),
                                      {"Origin":base,"X-Jarvis":token,"Content-Type":"application/json"})
                    with urlopen(request, timeout=10) as response:
                        return response.read().decode()
                for phrase in ("open calendar", "Hey Jarvis, open  calendar.", "launch calander"):
                    self.assertEqual(run(phrase), "Jarvis Calendar")
                with urlopen(base+"/calendar", timeout=10) as response:
                    self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
                    self.assertIn(calendar.month_name[datetime.date.today().month], response.read().decode())
                with self.assertRaises(HTTPError) as error:
                    run("Explain gravity")
                self.assertEqual(error.exception.code,503)
                self.assertEqual(run("open calendar"), "Jarvis Calendar")
            finally:
                process.terminate()
                process.wait(timeout=10)
                process.stdout.close()


if __name__ == "__main__":
    unittest.main()
