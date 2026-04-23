from flask import Flask, jsonify
from flask_cors import CORS
import logging
import sys

from config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)
settings = get_settings()


def create_app() -> Flask:
    app = Flask(__name__)
    
    app.config['SECRET_KEY'] = settings.FLASK_SECRET_KEY
    app.config['JSON_AS_ASCII'] = False
    app.config['JSON_SORT_KEYS'] = False
    
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    from monitoring.backend.routes import register_routes
    register_routes(app)
    
    @app.route('/')
    def index():
        return jsonify({
            "name": "Public Opinion Monitoring API",
            "version": "1.0.0",
            "endpoints": {
                "health": "/api/health",
                "stats": "/api/stats",
                "comments": "/api/comments",
                "trends": "/api/trends",
                "distribution": "/api/distribution",
                "peaks": "/api/peaks",
                "alerts": "/api/alerts",
                "analyze": "/api/analyze"
            }
        })
    
    logger.info("Flask application created successfully")
    return app


app = create_app()


if __name__ == '__main__':
    logger.info(f"Starting Flask server on port {settings.FLASK_PORT}...")
    app.run(
        host='0.0.0.0',
        port=settings.FLASK_PORT,
        debug=settings.FLASK_DEBUG,
        threaded=True
    )
