import os
from flask import Flask
from .db import init_db, seed_demo

def create_app():
    app = Flask(__name__, static_folder="../static", static_url_path="/static")
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "ultronreq-dev-key"),
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,
        UPLOAD_FOLDER=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploads")),
        DATABASE=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app.db")),
    )
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    init_db(app.config["DATABASE"])
    if os.getenv("DEMO_MODE", "true").lower() == "true":
        seed_demo(app.config["DATABASE"])
    from .routes import bp
    app.register_blueprint(bp)
    return app
