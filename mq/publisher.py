from typing import Dict, Any, Optional
import json
import logging
from dataclasses import dataclass, asdict
from enum import Enum
import time

import pika
from pika.exceptions import AMQPConnectionError, ChannelClosedByBroker

from config import get_settings

logger = logging.getLogger(__name__)


class MessageType(Enum):
    RAW_COMMENT = "raw_comment"
    RAW_COMMENTS_BATCH = "raw_comments_batch"
    ANALYZED_COMMENT = "analyzed_comment"
    ANALYZED_COMMENTS_BATCH = "analyzed_comments_batch"
    ALERT = "alert"
    CRAWLER_TASK = "crawler_task"
    ANALYSIS_TASK = "analysis_task"


@dataclass
class MessageEnvelope:
    message_type: str
    timestamp: float
    data: Dict[str, Any]
    message_id: Optional[str] = None
    source: Optional[str] = None
    
    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'MessageEnvelope':
        data = json.loads(json_str)
        return cls(**data)


class MessagePublisher:
    def __init__(self):
        self.settings = get_settings()
        self._connection = None
        self._channel = None
        self._declared_queues = set()
        
        self._queues = {
            "raw_comments": self.settings.QUEUE_RAW_COMMENTS,
            "analyzed_comments": self.settings.QUEUE_ANALYZED_COMMENTS,
            "alerts": self.settings.QUEUE_ALERTS
        }
    
    def _connect(self):
        if self._connection and not self._connection.is_closed:
            return
        
        logger.info("Connecting to RabbitMQ...")
        
        credentials = pika.PlainCredentials(
            self.settings.RABBITMQ_USERNAME,
            self.settings.RABBITMQ_PASSWORD
        )
        
        parameters = pika.ConnectionParameters(
            host=self.settings.RABBITMQ_HOST,
            port=self.settings.RABBITMQ_PORT,
            credentials=credentials,
            connection_attempts=5,
            retry_delay=2
        )
        
        self._connection = pika.BlockingConnection(parameters)
        self._channel = self._connection.channel()
        
        logger.info("Connected to RabbitMQ successfully")
    
    def _declare_queue(self, queue_name: str):
        if queue_name in self._declared_queues:
            return
        
        self._connect()
        self._channel.queue_declare(queue=queue_name, durable=True)
        self._declared_queues.add(queue_name)
    
    def _publish_to_queue(self, queue_name: str, message: MessageEnvelope):
        self._declare_queue(queue_name)
        
        try:
            self._channel.basic_publish(
                exchange='',
                routing_key=queue_name,
                body=message.to_json(),
                properties=pika.BasicProperties(
                    delivery_mode=2,
                    content_type='application/json'
                )
            )
            logger.debug(f"Published message to {queue_name}: {message.message_type}")
        except (AMQPConnectionError, ChannelClosedByBroker) as e:
            logger.warning(f"Connection error, reconnecting: {e}")
            self._connection = None
            self._channel = None
            self._declared_queues.clear()
            self._publish_to_queue(queue_name, message)
    
    def publish_raw_comment(self, comment: Dict[str, Any], source: str = "crawler"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.RAW_COMMENT.value,
            timestamp=time.time(),
            data=comment,
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_RAW_COMMENTS, message)
        logger.debug(f"Published raw comment: {comment.get('comment_id', 'unknown')}")
    
    def publish_raw_comments_batch(self, comments: list, source: str = "crawler"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.RAW_COMMENTS_BATCH.value,
            timestamp=time.time(),
            data={"comments": comments, "count": len(comments)},
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_RAW_COMMENTS, message)
        logger.info(f"Published batch of {len(comments)} raw comments")
    
    def publish_analyzed_comment(self, analyzed_comment: Dict[str, Any], source: str = "analyzer"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.ANALYZED_COMMENT.value,
            timestamp=time.time(),
            data=analyzed_comment,
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_ANALYZED_COMMENTS, message)
        logger.debug(f"Published analyzed comment: {analyzed_comment.get('comment_id', 'unknown')}")
    
    def publish_analyzed_comments_batch(self, analyzed_comments: list, source: str = "analyzer"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.ANALYZED_COMMENTS_BATCH.value,
            timestamp=time.time(),
            data={"comments": analyzed_comments, "count": len(analyzed_comments)},
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_ANALYZED_COMMENTS, message)
        logger.info(f"Published batch of {len(analyzed_comments)} analyzed comments")
    
    def publish_alert(self, alert_data: Dict[str, Any], source: str = "monitor"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.ALERT.value,
            timestamp=time.time(),
            data=alert_data,
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_ALERTS, message)
        logger.warning(f"Published alert: {alert_data.get('alert_level', 'unknown')} - {alert_data.get('message', '')}")
    
    def publish_crawler_task(self, task_data: Dict[str, Any], source: str = "api"):
        import uuid
        
        message = MessageEnvelope(
            message_type=MessageType.CRAWLER_TASK.value,
            timestamp=time.time(),
            data=task_data,
            message_id=str(uuid.uuid4()),
            source=source
        )
        
        self._publish_to_queue(self.settings.QUEUE_RAW_COMMENTS, message)
        logger.info(f"Published crawler task: {task_data}")
    
    def close(self):
        if self._channel is not None:
            try:
                self._channel.close()
            except Exception as e:
                logger.warning(f"Error closing channel: {e}")
        
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception as e:
                logger.warning(f"Error closing connection: {e}")
        
        self._channel = None
        self._connection = None
        self._declared_queues.clear()
        
        logger.info("RabbitMQ publisher closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
