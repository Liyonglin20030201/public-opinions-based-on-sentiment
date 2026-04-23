#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
情感分析脚本 - 对采集到的评论进行情感分析
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import logging
import time
import threading
from typing import Optional, List, Dict

from config import get_settings
from data_crawler.storage import MongoDBStorage
from sentiment_analysis import SentimentClassifier, ModelFinetuner, TrainingConfig
from mq.publisher import MessagePublisher
from mq.consumer import MessageConsumer, RawCommentsHandler
from monitoring.backend.alert import AlertManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
settings = get_settings()


class SentimentAnalyzer:
    def __init__(
        self,
        model_path: Optional[str] = None,
        device: Optional[str] = None,
        use_mq: bool = True,
        use_db: bool = True,
        enable_alerts: bool = True
    ):
        self.model_path = model_path or settings.MODEL_SAVE_PATH
        self.device = device
        self.use_mq = use_mq
        self.use_db = use_db
        self.enable_alerts = enable_alerts
        
        self.classifier: Optional[SentimentClassifier] = None
        self.storage: Optional[MongoDBStorage] = None
        self.publisher: Optional[MessagePublisher] = None
        self.alert_manager: Optional[AlertManager] = None
        self.consumer: Optional[MessageConsumer] = None
        
        self._running = False
        self._stats = {
            'total_analyzed': 0,
            'positive': 0,
            'neutral': 0,
            'negative': 0,
            'alerts_generated': 0
        }
    
    def _init(self):
        logger.info("Initializing Sentiment Analyzer...")
        
        self.classifier = SentimentClassifier(
            model_path=self.model_path,
            device=self.device
        )
        
        if self.use_db:
            self.storage = MongoDBStorage()
        
        if self.use_mq:
            self.publisher = MessagePublisher()
        
        if self.enable_alerts:
            self.alert_manager = AlertManager()
        
        logger.info("Sentiment Analyzer initialized successfully")
    
    def analyze_single_comment(self, comment: Dict) -> Optional[Dict]:
        if not self.classifier:
            self._init()
        
        try:
            analyzed_comment = self.classifier.analyze_comment_data(comment)
            
            self._stats['total_analyzed'] += 1
            label = analyzed_comment.get('sentiment_label', 'neutral')
            if label == 'positive':
                self._stats['positive'] += 1
            elif label == 'negative':
                self._stats['negative'] += 1
            else:
                self._stats['neutral'] += 1
            
            if self.alert_manager:
                alert = self.alert_manager.check_alert(analyzed_comment)
                if alert:
                    self._stats['alerts_generated'] += 1
            
            if self.use_db and self.storage:
                self.storage.save_analyzed_comment(analyzed_comment)
                self.storage.update_comment_analyzed(comment.get('comment_id', ''))
            
            if self.use_mq and self.publisher:
                self.publisher.publish_analyzed_comment(analyzed_comment, source="analyzer")
            
            logger.debug(f"Analyzed comment: {comment.get('comment_id', 'unknown')} -> {label}")
            return analyzed_comment
            
        except Exception as e:
            logger.error(f"Error analyzing comment: {e}", exc_info=True)
            return None
    
    def analyze_batch(self, comments: List[Dict], batch_size: int = 32) -> List[Dict]:
        if not self.classifier:
            self._init()
        
        results = []
        
        for i in range(0, len(comments), batch_size):
            batch = comments[i:i + batch_size]
            logger.info(f"Analyzing batch {i//batch_size + 1}: {len(batch)} comments")
            
            try:
                analyzed_batch = self.classifier.analyze_comments_batch(batch)
                
                for analyzed_comment in analyzed_batch:
                    self._stats['total_analyzed'] += 1
                    label = analyzed_comment.get('sentiment_label', 'neutral')
                    if label == 'positive':
                        self._stats['positive'] += 1
                    elif label == 'negative':
                        self._stats['negative'] += 1
                    else:
                        self._stats['neutral'] += 1
                    
                    if self.alert_manager:
                        alert = self.alert_manager.check_alert(analyzed_comment)
                        if alert:
                            self._stats['alerts_generated'] += 1
                    
                    results.append(analyzed_comment)
                
                if self.use_db and self.storage:
                    self.storage.save_analyzed_comments_batch(analyzed_batch)
                
                if self.use_mq and self.publisher:
                    self.publisher.publish_analyzed_comments_batch(analyzed_batch, source="analyzer")
                
            except Exception as e:
                logger.error(f"Error analyzing batch: {e}", exc_info=True)
        
        return results
    
    def analyze_pending_comments(self, limit: int = 1000) -> int:
        if not self.storage:
            self._init()
        
        if not self.storage:
            logger.error("Database not available")
            return 0
        
        logger.info(f"Looking for pending comments to analyze (limit: {limit})")
        
        pending_comments = self.storage.get_raw_comments(
            limit=limit,
            not_analyzed_only=True
        )
        
        if not pending_comments:
            logger.info("No pending comments to analyze")
            return 0
        
        logger.info(f"Found {len(pending_comments)} pending comments")
        
        results = self.analyze_batch(pending_comments)
        
        logger.info(f"Analyzed {len(results)} comments")
        return len(results)
    
    def start_mq_consumer(self):
        if not self.classifier:
            self._init()
        
        def handle_comment(comment: Dict):
            self.analyze_single_comment(comment)
        
        handler = RawCommentsHandler(callback=handle_comment)
        
        self.consumer = MessageConsumer()
        self.consumer.register_handler(handler)
        
        self._running = True
        logger.info("Starting MQ consumer for sentiment analysis...")
        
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
    
    def get_stats(self) -> Dict:
        return self._stats.copy()
    
    def close(self):
        self._running = False
        
        if self.consumer:
            self.consumer.stop_consuming()
        
        if self.publisher:
            self.publisher.close()
        
        if self.storage:
            self.storage.close()
        
        if self.alert_manager:
            self.alert_manager.close()
        
        logger.info("Sentiment Analyzer closed")
        logger.info(f"Final stats: {self._stats}")
    
    def __enter__(self):
        self._init()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def finetune_model(
    data_file: str,
    output_path: str,
    epochs: int = 4,
    batch_size: int = 16
):
    logger.info(f"Starting model fine-tuning with data: {data_file}")
    
    config = TrainingConfig(
        epochs=epochs,
        batch_size=batch_size,
        model_save_path=output_path
    )
    
    finetuner = ModelFinetuner()
    
    try:
        train_loader, val_loader, test_loader = finetuner.prepare_dataloaders_from_file(
            data_file,
            batch_size=batch_size
        )
        
        metrics = finetuner.train(train_loader, val_loader, config)
        
        if test_loader:
            finetuner.test(test_loader)
        
        logger.info("Model fine-tuning completed successfully")
        return metrics
        
    except Exception as e:
        logger.error(f"Error during fine-tuning: {e}", exc_info=True)
        raise


def run_analyzer():
    parser = argparse.ArgumentParser(
        description='情感分析脚本 - 对评论数据进行情感分类'
    )
    
    parser.add_argument(
        '--model-path',
        type=str,
        help='自定义模型路径'
    )
    
    parser.add_argument(
        '--device',
        choices=['cpu', 'cuda'],
        help='运行设备 (默认自动选择)'
    )
    
    parser.add_argument(
        '--batch',
        action='store_true',
        help='批量分析数据库中待处理的评论'
    )
    
    parser.add_argument(
        '--limit',
        type=int,
        default=1000,
        help='批量分析时的最大评论数量 (默认: 1000)'
    )
    
    parser.add_argument(
        '--mq-consumer',
        action='store_true',
        help='启动消息队列消费者模式'
    )
    
    parser.add_argument(
        '--no-mq',
        action='store_true',
        help='不使用消息队列'
    )
    
    parser.add_argument(
        '--no-db',
        action='store_true',
        help='不使用数据库'
    )
    
    parser.add_argument(
        '--no-alerts',
        action='store_true',
        help='禁用警报功能'
    )
    
    parser.add_argument(
        '--finetune',
        action='store_true',
        help='进行模型微调'
    )
    
    parser.add_argument(
        '--data-file',
        type=str,
        help='微调时的训练数据文件 (CSV/Excel)'
    )
    
    parser.add_argument(
        '--output-path',
        type=str,
        help='微调后模型的保存路径'
    )
    
    parser.add_argument(
        '--epochs',
        type=int,
        default=4,
        help='训练轮数 (默认: 4)'
    )
    
    parser.add_argument(
        '--batch-size',
        type=int,
        default=16,
        help='批次大小 (默认: 16)'
    )
    
    args = parser.parse_args()
    
    try:
        if args.finetune:
            if not args.data_file or not args.output_path:
                parser.error("Fine-tuning requires --data-file and --output-path")
            
            finetune_model(
                args.data_file,
                args.output_path,
                epochs=args.epochs,
                batch_size=args.batch_size
            )
        else:
            analyzer = SentimentAnalyzer(
                model_path=args.model_path,
                device=args.device,
                use_mq=not args.no_mq,
                use_db=not args.no_db,
                enable_alerts=not args.no_alerts
            )
            
            with analyzer:
                if args.mq_consumer:
                    analyzer.start_mq_consumer()
                elif args.batch:
                    count = analyzer.analyze_pending_comments(limit=args.limit)
                    print(f"\n分析完成! 共分析 {count} 条评论")
                    print(f"统计: {analyzer.get_stats()}")
                else:
                    parser.print_help()
                    print("\n示例用法:")
                    print("  python scripts/start_analysis.py --batch --limit 1000")
                    print("  python scripts/start_analysis.py --mq-consumer")
                    print("  python scripts/start_analysis.py --finetune --data-file ./data/train.csv --output-path ./models/finetuned.pt")
                    
    except KeyboardInterrupt:
        logger.info("Analyzer interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Analyzer failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    run_analyzer()
