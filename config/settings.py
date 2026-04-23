import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path('.') / '.env'
load_dotenv(dotenv_path=env_path)


class Settings:
    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
    MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "public_opinions_db")

    RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
    RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
    RABBITMQ_USERNAME = os.getenv("RABBITMQ_USERNAME", "guest")
    RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")

    FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")
    FLASK_DEBUG = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))

    NEGATIVE_ALERT_THRESHOLD = float(os.getenv("NEGATIVE_ALERT_THRESHOLD", "0.7"))
    ALERT_EMAIL = os.getenv("ALERT_EMAIL", "alert@example.com")

    SELENIUM_HEADLESS = os.getenv("SELENIUM_HEADLESS", "True").lower() == "true"
    CHROME_DRIVER_PATH = os.getenv("CHROME_DRIVER_PATH", None)

    BERT_MODEL_NAME = os.getenv("BERT_MODEL_NAME", "bert-base-chinese")
    MODEL_SAVE_PATH = os.getenv("MODEL_SAVE_PATH", "./models/sentiment_model.pt")

    QUEUE_RAW_COMMENTS = "raw_comments_queue"
    QUEUE_ANALYZED_COMMENTS = "analyzed_comments_queue"
    QUEUE_ALERTS = "alerts_queue"

    COLLECTION_RAW_COMMENTS = "raw_comments"
    COLLECTION_ANALYZED_COMMENTS = "analyzed_comments"
    COLLECTION_ALERTS = "alerts"


_settings = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
