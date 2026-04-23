from typing import Dict, Any, List, Optional
from enum import Enum
import time
import threading
from collections import deque
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging

from config import get_settings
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


class AlertManager:
    def __init__(self):
        self.settings = get_settings()
        self._threshold = self.settings.NEGATIVE_ALERT_THRESHOLD
        
        self._recent_alerts: deque = deque(maxlen=1000)
        self._alert_count = 0
        self._alert_count_lock = threading.Lock()
        
        self._negative_comments_window: deque = deque(maxlen=1000)
        self._window_size_minutes = 5
        
        self._publisher: Optional[MessagePublisher] = None
    
    def _get_publisher(self) -> MessagePublisher:
        if self._publisher is None:
            self._publisher = MessagePublisher()
        return self._publisher
    
    def check_alert(self, analyzed_comment: Dict[str, Any]) -> Optional[Alert]:
        sentiment_score = analyzed_comment.get('sentiment_score', 0.0)
        confidence = analyzed_comment.get('confidence', 0.0)
        sentiment_label = analyzed_comment.get('sentiment_label', 'neutral')
        
        if sentiment_label == 'negative' and sentiment_score <= -self._threshold:
            alert_level = self._determine_alert_level(sentiment_score, confidence)
            
            self._negative_comments_window.append({
                'timestamp': time.time(),
                'score': sentiment_score,
                'confidence': confidence
            })
            
            window_threshold = self._check_window_alert()
            if window_threshold:
                alert_level = AlertLevel.CRITICAL
            
            alert = self._create_alert(
                analyzed_comment=analyzed_comment,
                alert_level=alert_level,
                alert_type="negative_sentiment"
            )
            
            self._store_alert(alert)
            self._publish_alert(alert)
            
            return alert
        
        return None
    
    def _determine_alert_level(self, sentiment_score: float, confidence: float) -> AlertLevel:
        abs_score = abs(sentiment_score)
        
        if abs_score >= 0.9 and confidence >= 0.9:
            return AlertLevel.CRITICAL
        elif abs_score >= 0.8 and confidence >= 0.8:
            return AlertLevel.HIGH
        elif abs_score >= 0.7 and confidence >= 0.7:
            return AlertLevel.MEDIUM
        else:
            return AlertLevel.LOW
    
    def _check_window_alert(self) -> bool:
        now = time.time()
        window_start = now - (self._window_size_minutes * 60)
        
        recent_negative = [
            c for c in self._negative_comments_window
            if c['timestamp'] >= window_start
        ]
        
        total_comments = len(recent_negative)
        if total_comments < 3:
            return False
        
        avg_score = sum(c['score'] for c in recent_negative) / total_comments
        
        if total_comments >= 10 or (total_comments >= 5 and avg_score <= -0.8):
            return True
        
        return False
    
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
                'reply_count': analyzed_comment.get('reply_count')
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
        
        prefix = prefix_map.get(alert_level, "⚠️")
        
        return f"{prefix}负面情感警报: 平台={platform}, 情感分数={score:.2f}, 内容='{text}...'"
    
    def _store_alert(self, alert: Alert):
        self._recent_alerts.append(alert)
        
        with self._alert_count_lock:
            self._alert_count += 1
        
        logger.warning(f"Alert created: {alert.message}")
    
    def _publish_alert(self, alert: Alert):
        try:
            publisher = self._get_publisher()
            publisher.publish_alert(alert.to_dict(), source="alert_manager")
        except Exception as e:
            logger.error(f"Failed to publish alert: {e}")
    
    def get_recent_alerts(
        self,
        limit: int = 100,
        alert_level: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        alerts = []
        
        for alert in list(self._recent_alerts)[-limit:]:
            if alert_level and alert.alert_level != alert_level:
                continue
            alerts.append(alert.to_dict())
        
        return alerts
    
    def get_alert_stats(self) -> Dict[str, Any]:
        now = time.time()
        window_start = now - 3600
        
        stats = {
            'total_alerts': self._alert_count,
            'alerts_last_hour': 0,
            'by_level': {
                'low': 0,
                'medium': 0,
                'high': 0,
                'critical': 0
            }
        }
        
        for alert in self._recent_alerts:
            if alert.created_at >= window_start:
                stats['alerts_last_hour'] += 1
            
            level = alert.alert_level
            if level in stats['by_level']:
                stats['by_level'][level] += 1
        
        stats['negative_comments_in_window'] = len(self._negative_comments_window)
        
        return stats
    
    def resolve_alert(self, alert_id: str, resolved_by: str = "system") -> bool:
        for alert in self._recent_alerts:
            if alert.alert_id == alert_id:
                alert.is_resolved = True
                alert.resolved_at = time.time()
                alert.resolved_by = resolved_by
                logger.info(f"Alert {alert_id} resolved by {resolved_by}")
                return True
        return False
    
    def set_threshold(self, threshold: float):
        self._threshold = threshold
        logger.info(f"Alert threshold set to: {threshold}")
    
    def close(self):
        if self._publisher is not None:
            self._publisher.close()
            self._publisher = None
