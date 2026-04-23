from typing import Dict, Any, List, Optional
from enum import Enum
import time
import threading
from collections import deque
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging

from config import get_settings
from data_crawler.storage import MongoDBStorage
from mq.publisher import MessagePublisher

logger = logging.getLogger(__name__)


class AlertLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Alert:
    alert_id: str
    alert_level: str
    alert_type: str
    message: str
    sentiment_score: float
    confidence: float
    comment_id: str
    video_id: str
    platform: str
    comment_text: str
    author_name: str
    created_at: float
    is_resolved: bool = False
    resolved_at: Optional[float] = None
    resolved_by: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WindowAlertConfig:
    window_size_minutes: int = 5
    min_comments_for_ratio: int = 10
    high_negative_ratio: float = 0.30
    critical_negative_ratio: float = 0.50
    min_negative_count_for_alert: int = 3
    high_negative_count: int = 15
    critical_negative_count: int = 50


class AlertManager:
    def __init__(self):
        self.settings = get_settings()
        self._threshold = self.settings.NEGATIVE_ALERT_THRESHOLD
        
        self._storage: Optional[MongoDBStorage] = None
        self._publisher: Optional[MessagePublisher] = None
        
        self._comments_window: deque = deque(maxlen=5000)
        self._lock = threading.Lock()
        
        self._window_config = WindowAlertConfig()
    
    def _get_storage(self) -> MongoDBStorage:
        if self._storage is None:
            self._storage = MongoDBStorage()
        return self._storage
    
    def _get_publisher(self) -> MessagePublisher:
        if self._publisher is None:
            self._publisher = MessagePublisher()
        return self._publisher
    
    def _get_window_boundary(self) -> float:
        return time.time() - (self._window_config.window_size_minutes * 60)
    
    def _get_window_stats(self) -> Dict[str, Any]:
        window_start = self._get_window_boundary()
        
        with self._lock:
            comments_in_window = [
                c for c in self._comments_window
                if c['timestamp'] >= window_start
            ]
        
        total = len(comments_in_window)
        positive_count = sum(1 for c in comments_in_window if c['label'] == 'positive')
        neutral_count = sum(1 for c in comments_in_window if c['label'] == 'neutral')
        negative_count = sum(1 for c in comments_in_window if c['label'] == 'negative')
        
        negative_ratio = negative_count / total if total > 0 else 0.0
        
        if negative_count > 0:
            avg_negative_score = sum(
                c['score'] for c in comments_in_window 
                if c['label'] == 'negative'
            ) / negative_count
        else:
            avg_negative_score = 0.0
        
        return {
            'total': total,
            'positive': positive_count,
            'neutral': neutral_count,
            'negative': negative_count,
            'negative_ratio': negative_ratio,
            'avg_negative_score': avg_negative_score
        }
    
    def check_alert(self, analyzed_comment: Dict[str, Any]) -> Optional[Alert]:
        sentiment_score = analyzed_comment.get('sentiment_score', 0.0)
        confidence = analyzed_comment.get('confidence', 0.0)
        sentiment_label = analyzed_comment.get('sentiment_label', 'neutral')
        
        with self._lock:
            self._comments_window.append({
                'timestamp': time.time(),
                'label': sentiment_label,
                'score': sentiment_score,
                'confidence': confidence
            })
        
        if sentiment_label == 'negative' and sentiment_score <= -self._threshold:
            alert_level = self._determine_alert_level(sentiment_score, confidence)
            
            window_alert_level = self._check_window_alert()
            if window_alert_level:
                if self._alert_level_priority(window_alert_level) > self._alert_level_priority(alert_level):
                    alert_level = window_alert_level
            
            alert = self._create_alert(
                analyzed_comment=analyzed_comment,
                alert_level=alert_level,
                alert_type="negative_sentiment"
            )
            
            self._store_alert(alert)
            self._publish_alert(alert)
            
            return alert
        
        return None
    
    def _alert_level_priority(self, level: AlertLevel) -> int:
        priority = {
            AlertLevel.LOW: 1,
            AlertLevel.MEDIUM: 2,
            AlertLevel.HIGH: 3,
            AlertLevel.CRITICAL: 4
        }
        return priority.get(level, 0)
    
    def _determine_alert_level(self, sentiment_score: float, confidence: float) -> AlertLevel:
        abs_score = abs(sentiment_score)
        
        if abs_score >= 0.95 and confidence >= 0.95:
            return AlertLevel.CRITICAL
        elif abs_score >= 0.9 and confidence >= 0.9:
            return AlertLevel.HIGH
        elif abs_score >= 0.8 and confidence >= 0.8:
            return AlertLevel.MEDIUM
        else:
            return AlertLevel.LOW
    
    def _check_window_alert(self) -> Optional[AlertLevel]:
        stats = self._get_window_stats()
        
        total = stats['total']
        negative = stats['negative']
        negative_ratio = stats['negative_ratio']
        
        if negative < self._window_config.min_negative_count_for_alert:
            return None
        
        if total >= self._window_config.min_comments_for_ratio:
            if negative_ratio >= self._window_config.critical_negative_ratio:
                logger.warning(
                    f"Window alert triggered: CRITICAL - "
                    f"total={total}, negative={negative}, ratio={negative_ratio:.2%}"
                )
                return AlertLevel.CRITICAL
            elif negative_ratio >= self._window_config.high_negative_ratio:
                logger.warning(
                    f"Window alert triggered: HIGH - "
                    f"total={total}, negative={negative}, ratio={negative_ratio:.2%}"
                )
                return AlertLevel.HIGH
        else:
            if negative >= self._window_config.critical_negative_count:
                logger.warning(
                    f"Window alert triggered (count): CRITICAL - "
                    f"negative count={negative}"
                )
                return AlertLevel.CRITICAL
            elif negative >= self._window_config.high_negative_count:
                logger.warning(
                    f"Window alert triggered (count): HIGH - "
                    f"negative count={negative}"
                )
                return AlertLevel.HIGH
        
        return None
    
    def _create_alert(
        self,
        analyzed_comment: Dict[str, Any],
        alert_level: AlertLevel,
        alert_type: str
    ) -> Alert:
        import uuid
        
        alert_id = str(uuid.uuid4())
        
        message = self._generate_alert_message(
            analyzed_comment, alert_level
        )
        
        return Alert(
            alert_id=alert_id,
            alert_level=alert_level.value,
            alert_type=alert_type,
            message=message,
            sentiment_score=analyzed_comment.get('sentiment_score', 0.0),
            confidence=analyzed_comment.get('confidence', 0.0),
            comment_id=analyzed_comment.get('comment_id', ''),
            video_id=analyzed_comment.get('video_id', ''),
            platform=analyzed_comment.get('platform', ''),
            comment_text=analyzed_comment.get('text', ''),
            author_name=analyzed_comment.get('author_name', ''),
            created_at=time.time(),
            metadata={
                'video_title': analyzed_comment.get('video_title'),
                'like_count': analyzed_comment.get('like_count'),
                'reply_count': analyzed_comment.get('reply_count'),
                'window_stats': self._get_window_stats()
            }
        )
    
    def _generate_alert_message(
        self,
        analyzed_comment: Dict[str, Any],
        alert_level: AlertLevel
    ) -> str:
        text = analyzed_comment.get('text', '')[:50]
        score = analyzed_comment.get('sentiment_score', 0.0)
        platform = analyzed_comment.get('platform', 'unknown')
        
        prefix_map = {
            AlertLevel.LOW: "⚠️ 低级别",
            AlertLevel.MEDIUM: "⚠️⚠️ 中级别",
            AlertLevel.HIGH: "🚨 高级别",
            AlertLevel.CRITICAL: "🚨🚨 紧急"
        }
        
        stats = self._get_window_stats()
        window_info = f"[窗口统计: {stats['negative']}/{stats['total']}={stats['negative_ratio']:.0%}]"
        
        prefix = prefix_map.get(alert_level, "⚠️")
        
        return (
            f"{prefix}负面情感警报: 平台={platform}, 情感分数={score:.2f}, "
            f"内容='{text}...' {window_info}"
        )
    
    def _store_alert(self, alert: Alert):
        try:
            storage = self._get_storage()
            alert_dict = alert.to_dict()
            storage.save_alert(alert_dict)
            logger.warning(f"Alert stored to DB: {alert.alert_level} - {alert.message[:80]}...")
        except Exception as e:
            logger.error(f"Failed to store alert to DB: {e}")
    
    def _publish_alert(self, alert: Alert):
        try:
            publisher = self._get_publisher()
            publisher.publish_alert(alert.to_dict(), source="alert_manager")
        except Exception as e:
            logger.error(f"Failed to publish alert: {e}")
    
    def get_recent_alerts(
        self,
        limit: int = 100,
        alert_level: Optional[str] = None,
        is_resolved: Optional[bool] = None
    ) -> List[Dict[str, Any]]:
        try:
            storage = self._get_storage()
            collection = storage.get_collection(self.settings.COLLECTION_ALERTS)
            
            import pymongo
            
            query = {}
            if alert_level:
                query["alert_level"] = alert_level
            if is_resolved is not None:
                query["is_resolved"] = is_resolved
            
            cursor = collection.find(query).sort("created_at", pymongo.DESCENDING).limit(limit)
            
            alerts = []
            for alert in cursor:
                if '_id' in alert:
                    del alert['_id']
                alerts.append(alert)
            
            return alerts
            
        except Exception as e:
            logger.error(f"Failed to get alerts from DB: {e}")
            return []
    
    def get_alert_stats(self) -> Dict[str, Any]:
        try:
            storage = self._get_storage()
            collection = storage.get_collection(self.settings.COLLECTION_ALERTS)
            
            import pymongo
            
            now = time.time()
            window_start = now - 3600
            
            total = collection.count_documents({})
            last_hour = collection.count_documents({"created_at": {"$gte": window_start}})
            
            pipeline = [
                {"$group": {
                    "_id": "$alert_level",
                    "count": {"$sum": 1}
                }}
            ]
            level_stats = list(collection.aggregate(pipeline))
            
            by_level = {
                'low': 0,
                'medium': 0,
                'high': 0,
                'critical': 0
            }
            
            for stat in level_stats:
                level = stat['_id']
                if level in by_level:
                    by_level[level] = stat['count']
            
            window_stats = self._get_window_stats()
            
            return {
                'total_alerts': total,
                'alerts_last_hour': last_hour,
                'by_level': by_level,
                'window_stats': {
                    'total_in_window': window_stats['total'],
                    'negative_in_window': window_stats['negative'],
                    'negative_ratio': window_stats['negative_ratio']
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to get alert stats from DB: {e}")
            window_stats = self._get_window_stats()
            return {
                'total_alerts': 0,
                'alerts_last_hour': 0,
                'by_level': {'low': 0, 'medium': 0, 'high': 0, 'critical': 0},
                'window_stats': {
                    'total_in_window': window_stats['total'],
                    'negative_in_window': window_stats['negative'],
                    'negative_ratio': window_stats['negative_ratio']
                }
            }
    
    def resolve_alert(self, alert_id: str, resolved_by: str = "system") -> bool:
        try:
            storage = self._get_storage()
            collection = storage.get_collection(self.settings.COLLECTION_ALERTS)
            
            result = collection.update_one(
                {"alert_id": alert_id},
                {"$set": {
                    "is_resolved": True,
                    "resolved_at": time.time(),
                    "resolved_by": resolved_by
                }}
            )
            
            if result.modified_count > 0:
                logger.info(f"Alert {alert_id} resolved by {resolved_by}")
                return True
            else:
                logger.warning(f"Alert {alert_id} not found for resolution")
                return False
                
        except Exception as e:
            logger.error(f"Failed to resolve alert in DB: {e}")
            return False
    
    def set_window_config(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self._window_config, key):
                setattr(self._window_config, key, value)
        logger.info(f"Window config updated: {kwargs}")
    
    def set_threshold(self, threshold: float):
        self._threshold = threshold
        logger.info(f"Alert threshold set to: {threshold}")
    
    def close(self):
        if self._publisher is not None:
            self._publisher.close()
            self._publisher = None
        
        if self._storage is not None:
            self._storage.close()
            self._storage = None
