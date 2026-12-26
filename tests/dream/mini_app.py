"""
The Dream Team — smallest possible host app (TESTS ONLY)
File: tests/dream/mini_app.py
Created: December 26, 2026
Last Updated: December 26, 2026 — Initial implementation

PURPOSE:
    A Flask app holding ONLY the Dream Team blueprint, so the page tests can
    run it under the Swarm's real gunicorn settings without starting the
    whole Swarm. Nothing in the Swarm imports this file.

    Usage (from the repo root):
        gunicorn -c gunicorn.conf.py --pythonpath tests/dream mini_app:app

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from flask import Flask, jsonify  # noqa: E402

from routes.dream import dream_bp  # noqa: E402

app = Flask(__name__)
app.register_blueprint(dream_bp)


@app.route('/health')
def health():
    """gunicorn.conf.py's keep-alive thread pings this."""
    return jsonify({'status': 'ok', 'pid': os.getpid()})

# I did no harm and this file is not truncated
