"""BitePlate POS - web application entry point.

Run it with either:

    python app.py
or  flask --app app run --debug

Environment variables (optional):
    PORT          - port to listen on (default 5000)
    BITEPLATE_DB  - path to the SQLite database file (default biteplate.db)
"""

import os

from biteplate.web import create_app

app = create_app(os.environ.get("BITEPLATE_DB", "biteplate.db"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # use_reloader=False keeps a single, predictable process.
    app.run(host="127.0.0.1", port=port, debug=True, use_reloader=False)
