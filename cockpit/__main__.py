"""Entry point:  python -m cockpit   (reads config.ini / config.local.ini / env)"""
import logging

import uvicorn

from .app import create_app
from .settings import Settings


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    s = Settings.load()
    uvicorn.run(create_app(s), host=s.http_host, port=s.http_port, log_level="info",
                access_log=False)  # no per-request lines: avoids constant disk writes


if __name__ == "__main__":
    main()
