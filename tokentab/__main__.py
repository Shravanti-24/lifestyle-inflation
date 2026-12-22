"""Runs TokenTab for yourself: the gateway and the dashboard, on this computer only."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

from tokentab import db
from tokentab.catalog import Catalog

ROOT = Path(__file__).parent.parent


def main():
    load_dotenv(ROOT / ".env")
    catalog = Catalog()
    connected = [n for n, p in catalog.providers.items() if os.environ.get(p["key_env"])]
    if not connected and not os.environ.get("TOKENTAB_SIMULATE"):
        sys.exit("No API keys found. Copy .env.example to .env and add at least one key.")

    # Held open here, so the local PostgreSQL outlives a restart of either program below.
    pool = db.open_pool(max_size=1)
    environment = os.environ | {"TOKENTAB_PERSONAL": "1"}
    commands = [
        ["uvicorn", "tokentab.api:app", "--host", "127.0.0.1", "--port", "8000"],
        ["streamlit", "run", "streamlit_app.py", "--server.address", "127.0.0.1"],
    ]
    programs = [
        subprocess.Popen([sys.executable, "-m", *command], cwd=ROOT, env=environment)
        for command in commands
    ]
    print("Gateway:   http://localhost:8000/v1\nDashboard: http://localhost:8501", flush=True)
    try:
        for program in programs:
            program.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for program in programs:
            program.terminate()
            program.wait()
        pool.close()


if __name__ == "__main__":
    main()
