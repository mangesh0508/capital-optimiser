"""Start the dashboard server on http://127.0.0.1:8000  (API docs at /docs). `python start.py` prepares everything first."""
import argparse

import uvicorn

if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("--port", type=int, default=8000)
    uvicorn.run("api.main:app", host="127.0.0.1", port=ask.parse_args().port)
