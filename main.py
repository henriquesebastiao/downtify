"""Downtify entry point: ``python main.py [web|auth-reset|db-migrate]``.

The server lives in the ``downtify`` package; the command line is
:mod:`downtify.cli` and the FastAPI app :mod:`downtify.web.app`.
"""

from downtify.cli import run

if __name__ == '__main__':
    run()
