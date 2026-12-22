"""Run one entry of jobs.json, several cases at a time."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

job = next(j for j in json.load(open("jobs.json")) if j["id"] == sys.argv[1])
with ThreadPoolExecutor(job.get("workers", 4)) as pool:
    list(pool.map(lambda c: subprocess.run([sys.executable, "case.py", json.dumps(c)]), job["cases"]))
