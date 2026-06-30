from anima_studio.app_factory import create_app
from anima_studio.config import load_config
import logging
import os


def main():
    config = load_config()
    app = create_app(config)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server_config = config.get("server", {})
    host = os.environ.get("ANIMA_HOST") or server_config.get(
        "host", "127.0.0.1")
    port = int(os.environ.get("ANIMA_PORT") or server_config.get("port", 7862))
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
