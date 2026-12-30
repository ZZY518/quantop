import argparse
import os

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--reload", action="store_true", help="enable uvicorn auto reload")
    parser.add_argument("--scheduler", action="store_true", help="enable in-process scheduled jobs and configured pushes")
    args = parser.parse_args()
    if args.scheduler:
        # The FastAPI app is imported by uvicorn in this process (and inherited on reload).
        # Without this flag scheduling is off, including automatic external pushes.
        os.environ["QUANTOP_SCHEDULER_ENABLED"] = "true"

    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
