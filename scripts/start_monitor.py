#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
舆情监测服务启动脚本
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import logging
import threading
import time

from config import get_settings
from monitoring.backend.app import create_app, app as flask_app
from mq.consumer import MessageConsumer, AnalyzedCommentsHandler, AlertsHandler
from data_crawler.storage import MongoDBStorage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
settings = get_settings()


class MonitoringService:
    def __init__(self):
        self.storage: Optional[MongoDBStorage] = None
        self.consumer: Optional[MessageConsumer] = None
        self._running = False
        self._stats = {
            'analyzed_comments_received': 0,
            'alerts_received': 0
        }
    
    def _init(self):
        logger.info("Initializing Monitoring Service...")
        self.storage = MongoDBStorage()
        logger.info("Monitoring Service initialized")
    
    def handle_analyzed_comment(self, comment: dict):
        self._stats['analyzed_comments_received'] += 1
        logger.debug(f"Received analyzed comment: {comment.get('comment_id', 'unknown')}")
        
        if self.storage:
            self.storage.save_analyzed_comment(comment)
    
    def handle_alert(self, alert: dict):
        self._stats['alerts_received'] += 1
        logger.warning(f"Received alert: {alert.get('alert_level', 'unknown')} - {alert.get('message', '')}")
        
        if self.storage:
            self.storage.save_alert(alert)
    
    def start_mq_consumer(self):
        if not self.storage:
            self._init()
        
        analyzed_handler = AnalyzedCommentsHandler(callback=self.handle_analyzed_comment)
        alerts_handler = AlertsHandler(callback=self.handle_alert)
        
        self.consumer = MessageConsumer()
        self.consumer.register_handler(analyzed_handler)
        self.consumer.register_handler(alerts_handler)
        
        self._running = True
        logger.info("Starting MQ consumer for monitoring...")
        
        try:
            self.consumer.start_consuming()
        except KeyboardInterrupt:
            logger.info("MQ consumer interrupted")
        finally:
            self._running = False
    
    def start_mq_consumer_in_background(self) -> threading.Thread:
        thread = threading.Thread(target=self.start_mq_consumer, daemon=True)
        thread.start()
        return thread
    
    def start_flask(self, debug: bool = False, port: int = None):
        port = port or settings.FLASK_PORT
        
        logger.info(f"Starting Flask server on port {port}...")
        flask_app.run(
            host='0.0.0.0',
            port=port,
            debug=debug,
            threaded=True,
            use_reloader=False
        )
    
    def get_stats(self) -> dict:
        return self._stats.copy()
    
    def close(self):
        self._running = False
        
        if self.consumer:
            self.consumer.stop_consuming()
        
        if self.storage:
            self.storage.close()
        
        logger.info("Monitoring Service closed")
        logger.info(f"Final stats: {self._stats}")
    
    def __enter__(self):
        self._init()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def run_monitor():
    parser = argparse.ArgumentParser(
        description='舆情监测服务 - 启动Flask后端服务'
    )
    
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=settings.FLASK_PORT,
        help=f'服务端口 (默认: {settings.FLASK_PORT})'
    )
    
    parser.add_argument(
        '--debug',
        action='store_true',
        help='启用调试模式'
    )
    
    parser.add_argument(
        '--mq-consumer',
        action='store_true',
        help='同时启动消息队列消费者'
    )
    
    parser.add_argument(
        '--mq-only',
        action='store_true',
        help='仅启动消息队列消费者，不启动Flask'
    )
    
    args = parser.parse_args()
    
    try:
        if args.mq_only:
            service = MonitoringService()
            with service:
                service.start_mq_consumer()
        else:
            if args.mq_consumer:
                service = MonitoringService()
                service.start_mq_consumer_in_background()
            
            logger.info(f"Starting monitoring service on port {args.port}")
            logger.info(f"Debug mode: {args.debug}")
            logger.info(f"API endpoints:")
            logger.info(f"  - GET  /api/health")
            logger.info(f"  - GET  /api/stats")
            logger.info(f"  - GET  /api/comments")
            logger.info(f"  - GET  /api/trends")
            logger.info(f"  - GET  /api/distribution")
            logger.info(f"  - GET  /api/peaks")
            logger.info(f"  - GET  /api/alerts")
            logger.info(f"  - POST /api/analyze")
            
            flask_app.run(
                host='0.0.0.0',
                port=args.port,
                debug=args.debug,
                threaded=True
            )
            
    except KeyboardInterrupt:
        logger.info("Monitoring service interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Monitoring service failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    run_monitor()
