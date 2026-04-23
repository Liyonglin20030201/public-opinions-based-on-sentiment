#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据采集脚本 - 用于抓取抖音/快手短视频评论数据
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import logging
import time
from typing import Optional

from config import get_settings
from data_crawler.base_crawler import CrawlerConfig
from data_crawler.crawlers import DouyinCrawler, KuaishouCrawler
from data_crawler.storage import MongoDBStorage
from mq.publisher import MessagePublisher

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
settings = get_settings()


def get_crawler(platform: str, headless: bool = True):
    config = CrawlerConfig(
        platform=platform,
        headless=headless
    )
    
    if platform == 'douyin':
        return DouyinCrawler(config)
    elif platform == 'kuaishou':
        return KuaishouCrawler(config)
    else:
        raise ValueError(f"Unsupported platform: {platform}")


def crawl_by_video_id(
    platform: str,
    video_id: str,
    max_comments: int = 100,
    headless: bool = True,
    publish_to_mq: bool = True,
    save_to_db: bool = True
):
    logger.info(f"Starting crawler for {platform} video: {video_id}")
    
    crawler = None
    storage = None
    publisher = None
    
    try:
        crawler = get_crawler(platform, headless)
        
        if save_to_db:
            storage = MongoDBStorage()
        
        if publish_to_mq:
            publisher = MessagePublisher()
        
        video_info = crawler.get_video_info(video_id)
        logger.info(f"Video info: {video_info}")
        
        comments = []
        for comment in crawler.get_comments_generator(video_id, max_comments):
            comment_dict = crawler.to_dict(comment)
            comments.append(comment_dict)
            
            if save_to_db and storage:
                storage.save_raw_comment(comment_dict)
            
            if publish_to_mq and publisher:
                publisher.publish_raw_comment(comment_dict, source=f"crawler_{platform}")
        
        logger.info(f"Successfully collected {len(comments)} comments")
        return comments
        
    except Exception as e:
        logger.error(f"Error during crawling: {e}", exc_info=True)
        raise
    finally:
        if crawler:
            crawler.close()
        if storage:
            storage.close()
        if publisher:
            publisher.close()


def crawl_by_keyword(
    platform: str,
    keyword: str,
    max_videos: int = 10,
    max_comments_per_video: int = 50,
    headless: bool = True,
    publish_to_mq: bool = True,
    save_to_db: bool = True
):
    logger.info(f"Starting crawler for {platform} with keyword: {keyword}")
    
    crawler = None
    storage = None
    publisher = None
    
    try:
        crawler = get_crawler(platform, headless)
        
        if save_to_db:
            storage = MongoDBStorage()
        
        if publish_to_mq:
            publisher = MessagePublisher()
        
        logger.info(f"Searching for videos with keyword: {keyword}")
        video_ids = crawler.search_by_keyword(keyword, max_videos=max_videos)
        logger.info(f"Found {len(video_ids)} videos")
        
        total_comments = 0
        
        for video_id in video_ids:
            logger.info(f"Processing video: {video_id}")
            
            try:
                video_info = crawler.get_video_info(video_id)
                video_title = video_info.get('title', '')
                logger.info(f"Video title: {video_title}")
                
                comment_count = 0
                for comment in crawler.get_comments_generator(video_id, max_comments_per_video):
                    comment_dict = crawler.to_dict(comment)
                    comment_count += 1
                    total_comments += 1
                    
                    if save_to_db and storage:
                        storage.save_raw_comment(comment_dict)
                    
                    if publish_to_mq and publisher:
                        publisher.publish_raw_comment(comment_dict, source=f"crawler_{platform}")
                
                logger.info(f"Collected {comment_count} comments from video {video_id}")
                
            except Exception as e:
                logger.error(f"Error processing video {video_id}: {e}")
                continue
            
            time.sleep(1)
        
        logger.info(f"Successfully collected {total_comments} comments from {len(video_ids)} videos")
        return total_comments
        
    except Exception as e:
        logger.error(f"Error during crawling: {e}", exc_info=True)
        raise
    finally:
        if crawler:
            crawler.close()
        if storage:
            storage.close()
        if publisher:
            publisher.close()


def generate_sample_data(
    platform: str = 'douyin',
    video_count: int = 5,
    comments_per_video: int = 20,
    publish_to_mq: bool = True,
    save_to_db: bool = True
):
    """生成示例评论数据，用于测试"""
    logger.info(f"Generating sample data for {platform}")
    
    import random
    import uuid
    
    crawler = None
    storage = None
    publisher = None
    
    try:
        crawler = get_crawler(platform, headless=True)
        
        if save_to_db:
            storage = MongoDBStorage()
        
        if publish_to_mq:
            publisher = MessagePublisher()
        
        total_comments = 0
        
        for i in range(video_count):
            video_id = f"sample_vid_{uuid.uuid4().hex[:12]}"
            logger.info(f"Generating comments for video: {video_id}")
            
            sample_comments = crawler.generate_sample_comments(video_id, count=comments_per_video)
            
            for comment in sample_comments:
                comment_dict = crawler.to_dict(comment)
                total_comments += 1
                
                if save_to_db and storage:
                    storage.save_raw_comment(comment_dict)
                
                if publish_to_mq and publisher:
                    publisher.publish_raw_comment(comment_dict, source=f"sample_generator")
            
            logger.info(f"Generated {len(sample_comments)} sample comments")
        
        logger.info(f"Successfully generated {total_comments} sample comments")
        return total_comments
        
    except Exception as e:
        logger.error(f"Error generating sample data: {e}", exc_info=True)
        raise
    finally:
        if crawler:
            crawler.close()
        if storage:
            storage.close()
        if publisher:
            publisher.close()


def run_crawler():
    parser = argparse.ArgumentParser(
        description='短视频评论数据采集脚本 - 抖音/快手平台'
    )
    
    parser.add_argument(
        '--platform', '-p',
        choices=['douyin', 'kuaishou'],
        default='douyin',
        help='目标平台: douyin 或 kuaishou (默认: douyin)'
    )
    
    parser.add_argument(
        '--video-id', '-v',
        type=str,
        help='单个视频ID，用于采集指定视频的评论'
    )
    
    parser.add_argument(
        '--keyword', '-k',
        type=str,
        help='搜索关键词，用于采集相关视频的评论'
    )
    
    parser.add_argument(
        '--max-videos',
        type=int,
        default=10,
        help='关键词搜索时采集的最大视频数量 (默认: 10)'
    )
    
    parser.add_argument(
        '--max-comments',
        type=int,
        default=100,
        help='每个视频采集的最大评论数量 (默认: 100)'
    )
    
    parser.add_argument(
        '--no-headless',
        action='store_true',
        help='禁用无头模式，显示浏览器窗口'
    )
    
    parser.add_argument(
        '--no-mq',
        action='store_true',
        help='不发布到消息队列'
    )
    
    parser.add_argument(
        '--no-db',
        action='store_true',
        help='不保存到数据库'
    )
    
    parser.add_argument(
        '--sample',
        action='store_true',
        help='生成示例数据用于测试'
    )
    
    args = parser.parse_args()
    
    try:
        if args.sample:
            generate_sample_data(
                platform=args.platform,
                video_count=args.max_videos,
                comments_per_video=args.max_comments,
                publish_to_mq=not args.no_mq,
                save_to_db=not args.no_db
            )
        elif args.video_id:
            crawl_by_video_id(
                platform=args.platform,
                video_id=args.video_id,
                max_comments=args.max_comments,
                headless=not args.no_headless,
                publish_to_mq=not args.no_mq,
                save_to_db=not args.no_db
            )
        elif args.keyword:
            crawl_by_keyword(
                platform=args.platform,
                keyword=args.keyword,
                max_videos=args.max_videos,
                max_comments_per_video=args.max_comments,
                headless=not args.no_headless,
                publish_to_mq=not args.no_mq,
                save_to_db=not args.no_db
            )
        else:
            parser.print_help()
            print("\n示例用法:")
            print("  python scripts/start_crawler.py --sample")
            print("  python scripts/start_crawler.py -p douyin -v 7485923748923749823")
            print("  python scripts/start_crawler.py -p kuaishou -k 科技 -max-videos 20")
            
    except KeyboardInterrupt:
        logger.info("Crawler interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Crawler failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    run_crawler()
