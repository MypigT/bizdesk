"""打包入口：uvicorn 直接跑 app.main:app，端口由 --port 传入。

dev:  uv run python run_server.py --port 8010
exe:  bizdesk-server.exe --port 8010
"""

import argparse
import multiprocessing
import sys

import uvicorn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()

    from app.main import app

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
