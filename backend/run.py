import os

from app import create_app
from app.config import env_bool

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("FLANGOMIU_API_PORT") or os.environ.get("PORT") or 5000)
    # Off by default: the Werkzeug debugger is remote code execution if it
    # ever runs on a reachable interface. The dev orchestrator
    # (scripts/dev.mjs, `npm run dev`) opts in explicitly via FLASK_DEBUG=1.
    debug = env_bool("FLASK_DEBUG", False)
    app.run(debug=debug, port=port)
