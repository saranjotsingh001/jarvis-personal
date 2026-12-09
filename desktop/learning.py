"""Daily local prompt evaluation. Benchmark answers are inert text."""
import datetime
import json
import os
import re
import sqlite3
import threading
from pathlib import Path
from difflib import SequenceMatcher

STRATEGIES = ("Answer directly and accurately.", "Check the requirements and arithmetic before answering. Follow the requested output format exactly.")
CHECKS = (("Output only the integer: 15 percent of 240.", "36"),
          ("Respond only with JSON containing one field count set to integer 3.", {"count":3}),
          ("Output only the Python built-in function name that returns the length of a list.", "len"),
          ("Output only the integer: minutes between 09:45 and 11:10.", "85"))


def db():
    root = Path.home() / "Jarvis Learning"
    root.mkdir(exist_ok=True)
    con = sqlite3.connect(root / "learning.sqlite")
    con.executescript("""CREATE TABLE IF NOT EXISTS examples(prompt TEXT PRIMARY KEY, correction TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS runs(day TEXT, model TEXT, strategy INTEGER, scores TEXT, PRIMARY KEY(day,model));""")
    return con


def remember(prompt, correction):
    if not prompt.strip() or not correction.strip():
        raise ValueError("Enter a question and the correction to remember.")
    with db() as con:
        con.execute("INSERT OR REPLACE INTO examples VALUES (?,?)",(prompt.strip()[:2000],correction.strip()[:2000]))


def guidance(prompt, model):
    with db() as con:
        row = con.execute("SELECT strategy FROM runs WHERE model=? ORDER BY day DESC LIMIT 1",(model,)).fetchone()
        examples = con.execute("SELECT prompt, correction FROM examples ORDER BY rowid DESC LIMIT 500").fetchall()
    ranked = [(SequenceMatcher(None,prompt[:2000].lower(),q.lower()).ratio(),c) for q,c in examples]
    score, correction = max(ranked,default=(0,""))
    return STRATEGIES[row[0] if row else 0] + ("\nUser correction for a similar question: "+correction if score >= .78 else "")


def evaluate(api, local):
    base = os.environ.get("JARVIS_API","http://127.0.0.1:8000/v1")
    model = os.environ.get("JARVIS_MODEL") or api(local, base+"/models")["data"][0]["id"]
    day = datetime.date.today().isoformat()
    with db() as con:
        if con.execute("SELECT 1 FROM runs WHERE day=? AND model=?",(day,model)).fetchone():
            return
        prev = con.execute("SELECT strategy FROM runs WHERE model=? ORDER BY day DESC LIMIT 1",(model,)).fetchone()
    scores = []
    for instruction in STRATEGIES:
        correct = 0
        for question, expected in CHECKS:
            payload = {"model":model,"temperature":0,"stream":False,"messages":[{"role":"system","content":instruction},{"role":"user","content":question}]}
            raw = api(local,base+"/chat/completions",payload)["choices"][0]["message"]["content"].strip()
            if isinstance(expected,dict):
                try:
                    ok = json.loads(raw) == expected
                except ValueError:
                    ok = False
            else:
                ok = raw == expected
            correct += int(ok)
        scores.append(correct)
    incumbent = prev[0] if prev else 0
    winner = incumbent if scores[incumbent] == max(scores) else scores.index(max(scores))
    with db() as con:
        con.execute("INSERT OR IGNORE INTO runs VALUES (?,?,?,?)",(day,model,winner,json.dumps(scores)))


def monitor(api,local):
    while True:
        try:
            evaluate(api,local)
        except Exception as error:
            print("Daily check pending:", str(error),flush=True)
        threading.Event().wait(3600)


def status():
    with db() as con:
        row = con.execute("SELECT day,model,strategy,scores FROM runs ORDER BY day DESC,rowid DESC LIMIT 1").fetchone()
        n = con.execute("SELECT COUNT(*) FROM examples").fetchone()[0]
    return f"Saved corrections: {n}. " + (f"Last check {row[0]}, {row[1]}. Scores out of 4: {row[3]}. Active strategy: {row[2]+1}." if row else "Daily check pending. Start the local model server and keep Jarvis open.")
