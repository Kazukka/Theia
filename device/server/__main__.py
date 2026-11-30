"""
Start Theia's web server:

    set THEIA_ACCESS_CODE=choose-a-secret-code
    venv\\Scripts\\python.exe -m server

It refuses to start without an access code of at least 8 characters, so the
server is never open to everyone. It only listens on this computer
(127.0.0.1); the Cloudflare tunnel is what makes it reachable from the
website.
"""

import os
import sys

import uvicorn

import config


def main() -> None:
    code = os.environ.get("THEIA_ACCESS_CODE", "")
    if len(code) < 8:
        print("Set THEIA_ACCESS_CODE to a secret of at least 8 characters first, e.g.\n"
              "    set THEIA_ACCESS_CODE=pick-something-long")
        sys.exit(1)
    uvicorn.run("server.app:app", host="127.0.0.1", port=config.SERVER_PORT,
                ws_max_size=2 * 1024 * 1024,  # one frame or audio chunk, no more
                log_level="warning")


if __name__ == "__main__":
    main()
