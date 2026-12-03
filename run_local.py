"""Run the demo: python run_local.py  ->  http://127.0.0.1:8765

Needs GEMINI_API_KEY in the environment, or a GEMINI_API_KEY= line in a .env file
(./.env by default, or the file named by GEMINI_ENV). The key is never printed.
"""
import os
from pathlib import Path

import uvicorn

if not os.environ.get("GEMINI_API_KEY"):
    env = Path(os.environ.get("GEMINI_ENV", Path(__file__).with_name(".env")))
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = line.split("=", 1)[1].strip().strip('"')
if not os.environ.get("GEMINI_API_KEY"):
    raise SystemExit("Set GEMINI_API_KEY (or put GEMINI_API_KEY=... in .env)")
os.chdir(Path(__file__).parent)
uvicorn.run("server:app", host="127.0.0.1", port=8765, log_level="warning")
