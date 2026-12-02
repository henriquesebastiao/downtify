"""Old launcher of the trash worker, kept for existing deployments.

The worker moved to :mod:`downtify.library.trash_worker`; start it with
``python -m downtify.library.trash_worker``. This file only keeps the
old ``python -m downtify.trash_worker`` command working - nothing
imports it.
"""

from __future__ import annotations

import sys

from downtify.library.trash_worker import main

if __name__ == '__main__':
    print(
        'note: "python -m downtify.trash_worker" is deprecated; use '
        '"python -m downtify.library.trash_worker"',
        file=sys.stderr,
    )
    main()
