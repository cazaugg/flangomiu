import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("FLANGOMIU_API_PORT") or os.environ.get("PORT") or 5000)
    debug = (os.environ.get("FLASK_DEBUG") or "1").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }
    app.run(debug=debug, port=port)
