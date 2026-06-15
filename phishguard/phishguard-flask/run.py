#!/usr/bin/env python3
"""
PhishGuard Pro — Flask Entry Point
Run locally:  python run.py
Run via Docker: gunicorn "run:create_app()"
"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True,
        use_reloader=True,
    )
