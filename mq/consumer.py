from typing import Dict, Any, Optional, Callable, List
from abc import ABC, abstractmethod
import json
import logging
import threading
from dataclasses import dataclass, asdict
from enum import Enum
import time

import pika
from pika.exceptions import AMQPConnectionError, ChannelClosedByBroker

from config import get_settings
from mq.publisher import MessageEnvelope, MessageType

logger = logging.getLogger(__name__)


class BaseMessageHandler(ABC):
    @abstractmethod
    def handle_message(self, message: MessageEnvelope) -> bool:
        pass
    
    @abstractmethod
    def get_queue_name(self) -> str:
        pass


class RawCommentsHandler(BaseMessageHandler):
    def __init__(self, callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.callback = callback
        self.settings = get_settings()
    
    def get_queue_name(self) -> str:
        return self.settings.QUEUE_RAW_COMMENTS
    
    def handle_message(self, message: MessageEnvelope) -> bool:
        try:
            message_type = message.message_type
            
            if message_type == MessageType.RAW_COMMENT.value:
                comment = message.data
                if self.callback:
                    self.callback(comment)
                logger.debug(f"Handled raw comment: {comment.get('comment_id', 'unknown')}")
            
            elif message_type == MessageType.RAW_COMMENTS_BATCH.value:
                comments = message.data.get("comments", [])
                for comment in comments:
                    if self.callback:
                        self.callback(comment)
                logger.info(f"Handled batch of {len(comments)} raw comments")
            
            return True
            
        except Exception as e:
            logger.error(f"Error handling raw comment message: {e}")
            return False


class AnalyzedCommentsHandler(BaseMessageHandler):
    def __init__(self, callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.callback = callback
        self.settings = get_settings()
    
    def get_queue_name(self) -> str:
        return self.settings.QUEUE_ANALYZED_COMMENTS
    
    def handle_message(self, message: MessageEnvelope) -> bool:
        try:
            message_type = message.message_type
            
            if message_type == MessageType.ANALYZED_COMMENT.value:
                comment = message.data
                if self.callback:
                    self.callback(comment)
                logger.debug(f"Handled analyzed comment: {comment.get('comment_id', 'unknown')}")
            
            elif message_type == MessageType.ANALYZED_COMMENTS_BATCH.value:
                comments = message.data.get("comments", [])
                for comment in comments:
                    if self.callback:
                        self.callback(comment)
                logger.info(f"Handled batch of {len(comments)} analyzed comments")
            
            return True
            
        except Exception as e:
            logger.error(f"Error handling analyzed comment message: {e}")
            return False


class AlertsHandler(BaseMessageHandler):
    def __init__(self, callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.callback = callback
        self.settings = get_settings()
    
    def get_queue_name(self) -> str:
        return self.settings.QUEUE_ALERTS
    
    def handle_message(self, message: MessageEnvelope) -> bool:
        try:
            alert_data = message.data
            if self.callback:
                self.callback(alert_data)
            logger.warning(f"Handled alert: {alert_data.get('alert_level', 'unknown')}")
            return True
            
        except Exception as e:
            logger.error(f"Error handling alert message: {e}")
            return False


class MessageConsumer:
    def __init__(self):
        self.settings = get_settings()
        self._connection = None
        self._channel = None
        self._handlers: List[BaseMessageHandler] = []
        self._running = False
        self._thread: Optional[threading.Thread] = None
    
    def _connect(self):
        if self._connection and not self._connection.is_closed:
            return
        
        logger.info("Connecting to RabbitMQ for consuming...")
        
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
        
        logger.info("Connected to RabbitMQ for consuming successfully")
    
    def register_handler(self, handler: BaseMessageHandler):
        self._handlers.append(handler)
        logger.info(f"Registered handler for queue: {handler.get_queue_name()}")
    
    def _on_message(self, ch, method, properties, body):
        try:
            message = MessageEnvelope.from_json(body.decode('utf-8'))
            
            handler_found = False
            for handler in self._handlers:
                if method.routing_key == handler.get_queue_name():
                    handler_found = True
                    success = handler.handle_message(message)
                    if success:
                        ch.basic_ack(delivery_tag=method.delivery_tag)
                    else:
                        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
                    break
            
            if not handler_found:
                logger.warning(f"No handler found for queue: {method.routing_key}")
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
    
    def start_consuming(self, auto_start: bool = True):
        self._connect()
        
        queues_declared = set()
        for handler in self._handlers:
            queue_name = handler.get_queue_name()
            if queue_name not in queues_declared:
                self._channel.queue_declare(queue=queue_name, durable=True)
                queues_declared.add(queue_name)
            
            self._channel.basic_consume(
                queue=queue_name,
                on_message_callback=self._on_message,
                auto_ack=False
            )
            
            logger.info(f"Started consuming from queue: {queue_name}")
        
        self._running = True
        
        if auto_start:
            logger.info("Starting to consume messages...")
            try:
                self._channel.start_consuming()
            except KeyboardInterrupt:
                logger.info("Received keyboard interrupt, stopping...")
                self.stop_consuming()
    
    def start_consuming_in_thread(self) -> threading.Thread:
        self._thread = threading.Thread(target=self.start_consuming, daemon=True)
        self._thread.start()
        logger.info("Started consumer in background thread")
        return self._thread
    
    def stop_consuming(self):
        self._running = False
        
        if self._channel and self._channel.is_open:
            try:
                self._channel.stop_consuming()
            except Exception as e:
                logger.warning(f"Error stopping consuming: {e}")
        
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
        
        logger.info("Consumer stopped")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop_consuming()
