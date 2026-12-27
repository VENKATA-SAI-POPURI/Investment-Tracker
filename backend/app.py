"""Entry point: `gunicorn app:app` (Render) or `python app.py` (local dev on :5002)."""
from tracker import create_app

app = create_app()

if __name__ == "__main__":
    app.run(port=5002)      # this computer only, and never with the debugger, which can run any code
