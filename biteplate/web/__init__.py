"""Flask web layer for BitePlate.

The web layer is deliberately thin: it translates HTTP requests into calls on
the domain/service layer and renders templates. All business rules live in
``biteplate.domain``, ``biteplate.patterns`` and ``biteplate.services``.
"""

from __future__ import annotations

from pathlib import Path

from flask import Flask

from .routes import register_routes
from .state import AppState

_HERE = Path(__file__).resolve().parent.parent  # the biteplate package dir


def create_app(db_path: str = "biteplate.db") -> Flask:
    """Application factory - builds the Flask app and wires up the state."""
    app = Flask(
        __name__,
        template_folder=str(_HERE / "templates"),
        static_folder=str(_HERE / "static"),
    )
    # A fixed dev secret key is fine for a local prototype; in production this
    # would come from an environment variable (never hard-coded).
    app.secret_key = "biteplate-dev-key"

    state = AppState(db_path)
    register_routes(app, state)
    return app
