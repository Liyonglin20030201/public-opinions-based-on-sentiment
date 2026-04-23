from typing import Dict, Any, Optional
from flask import Flask, request, jsonify, Blueprint
import logging
import time

from config import get_settings
from data_crawler.storage import MongoDBStorage
from monitoring.backend.alert import AlertManager
from monitoring.backend.models import SentimentTrend

logger = logging.getLogger(__name__)
settings = get_settings()

api_bp = Blueprint('api', __name__)

storage: Optional[MongoDBStorage] = None
alert_manager: Optional[AlertManager] = None
sentiment_trend: Optional[SentimentTrend] = None


def get_storage() -> MongoDBStorage:
    global storage
    if storage is None:
        storage = MongoDBStorage()
    return storage


def get_alert_manager() -> AlertManager:
    global alert_manager
    if alert_manager is None:
        alert_manager = AlertManager()
    return alert_manager


def get_sentiment_trend() -> SentimentTrend:
    global sentiment_trend
    if sentiment_trend is None:
        sentiment_trend = SentimentTrend()
    return sentiment_trend


@api_bp.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "timestamp": time.time()
    })


@api_bp.route('/stats', methods=['GET'])
def get_stats():
    storage_inst = get_storage()
    alert_mgr = get_alert_manager()
    
    db_stats = storage_inst.get_stats()
    alert_stats = alert_mgr.get_alert_stats()
    
    return jsonify({
        "database": db_stats,
        "alerts": alert_stats
    })


@api_bp.route('/comments', methods=['GET'])
def get_comments():
    storage_inst = get_storage()
    
    video_id = request.args.get('video_id')
    platform = request.args.get('platform')
    sentiment_label = request.args.get('sentiment_label')
    limit = request.args.get('limit', 100, type=int)
    skip = request.args.get('skip', 0, type=int)
    
    start_time = request.args.get('start_time', type=float)
    end_time = request.args.get('end_time', type=float)
    
    if sentiment_label:
        collection = storage_inst.get_collection(settings.COLLECTION_ANALYZED_COMMENTS)
        query = {}
        if sentiment_label:
            query["sentiment_label"] = sentiment_label
        if start_time is not None or end_time is not None:
            time_query = {}
            if start_time is not None:
                time_query["$gte"] = start_time
            if end_time is not None:
                time_query["$lte"] = end_time
            query["analyzed_at"] = time_query
        
        import pymongo
        cursor = collection.find(query).sort("analyzed_at", pymongo.DESCENDING).skip(skip).limit(limit)
        comments = list(cursor)
    else:
        comments = storage_inst.get_analyzed_comments(
            sentiment_label=sentiment_label,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            skip=skip
        )
    
    for comment in comments:
        if '_id' in comment:
            comment['_id'] = str(comment['_id'])
    
    return jsonify({
        "count": len(comments),
        "comments": comments
    })


@api_bp.route('/comments/<comment_id>', methods=['GET'])
def get_comment_detail(comment_id: str):
    storage_inst = get_storage()
    
    collection = storage_inst.get_collection(settings.COLLECTION_ANALYZED_COMMENTS)
    comment = collection.find_one({"comment_id": comment_id})
    
    if not comment:
        collection_raw = storage_inst.get_collection(settings.COLLECTION_RAW_COMMENTS)
        comment = collection_raw.find_one({"comment_id": comment_id})
    
    if not comment:
        return jsonify({"error": "Comment not found"}), 404
    
    if '_id' in comment:
        comment['_id'] = str(comment['_id'])
    
    return jsonify(comment)


@api_bp.route('/trends', methods=['GET'])
def get_trends():
    trend = get_sentiment_trend()
    
    start_time = request.args.get('start_time', type=float)
    end_time = request.args.get('end_time', type=float)
    interval = request.args.get('interval_minutes', 60, type=int)
    platform = request.args.get('platform')
    
    result = trend.get_sentiment_over_time(
        start_time=start_time,
        end_time=end_time,
        interval_minutes=interval,
        platform=platform
    )
    
    return jsonify(result)


@api_bp.route('/distribution', methods=['GET'])
def get_distribution():
    trend = get_sentiment_trend()
    
    start_time = request.args.get('start_time', type=float)
    end_time = request.args.get('end_time', type=float)
    platform = request.args.get('platform')
    
    result = trend.get_sentiment_distribution(
        start_time=start_time,
        end_time=end_time,
        platform=platform
    )
    
    return jsonify(result)


@api_bp.route('/peaks', methods=['GET'])
def get_peaks():
    trend = get_sentiment_trend()
    
    start_time = request.args.get('start_time', type=float)
    end_time = request.args.get('end_time', type=float)
    threshold = request.args.get('threshold', 2.0, type=float)
    
    result = trend.get_peak_detection(
        start_time=start_time,
        end_time=end_time,
        threshold_multiplier=threshold
    )
    
    return jsonify({
        "peaks": result,
        "count": len(result)
    })


@api_bp.route('/alerts', methods=['GET'])
def get_alerts():
    alert_mgr = get_alert_manager()
    
    limit = request.args.get('limit', 100, type=int)
    alert_level = request.args.get('level')
    
    alerts = alert_mgr.get_recent_alerts(limit=limit, alert_level=alert_level)
    
    return jsonify({
        "count": len(alerts),
        "alerts": alerts
    })


@api_bp.route('/alerts/<alert_id>/resolve', methods=['POST'])
def resolve_alert(alert_id: str):
    alert_mgr = get_alert_manager()
    
    data = request.get_json() or {}
    resolved_by = data.get('resolved_by', 'api_user')
    
    success = alert_mgr.resolve_alert(alert_id, resolved_by)
    
    if success:
        return jsonify({"success": True, "message": "Alert resolved"})
    else:
        return jsonify({"error": "Alert not found"}), 404


@api_bp.route('/alerts/stats', methods=['GET'])
def get_alert_stats():
    alert_mgr = get_alert_manager()
    
    stats = alert_mgr.get_alert_stats()
    
    return jsonify(stats)


@api_bp.route('/analyze', methods=['POST'])
def analyze_comment():
    from sentiment_analysis import SentimentClassifier
    
    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({"error": "Text is required"}), 400
    
    text = data['text']
    comment_id = data.get('comment_id', '')
    
    classifier = SentimentClassifier()
    result = classifier.analyze(text, comment_id)
    
    return jsonify(result.to_dict())


@api_bp.route('/analyze/batch', methods=['POST'])
def analyze_comments_batch():
    from sentiment_analysis import SentimentClassifier
    
    data = request.get_json()
    if not data or 'texts' not in data:
        return jsonify({"error": "Texts array is required"}), 400
    
    texts = data['texts']
    comment_ids = data.get('comment_ids')
    
    classifier = SentimentClassifier()
    results = classifier.analyze_batch(texts, comment_ids)
    
    return jsonify({
        "count": len(results),
        "results": [r.to_dict() for r in results]
    })


def register_routes(app: Flask):
    app.register_blueprint(api_bp, url_prefix='/api')
    
    @app.after_request
    def after_request(response):
        response.headers.add('Access-Control-Allow-Origin', '*')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
        response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
        return response
    
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found"}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error"}), 500
