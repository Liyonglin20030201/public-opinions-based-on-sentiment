from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Generator
import time
import logging
from dataclasses import dataclass, field
from datetime import datetime

from config import get_settings
from utils import generate_comment_id, clean_comment_text, format_timestamp

logger = logging.getLogger(__name__)


@dataclass
class CrawlerConfig:
    platform: str
    headless: bool = True
    max_comments: int = 1000
    request_delay: float = 1.0
    timeout: int = 30
    scroll_pause_time: float = 1.5
    scroll_limit: int = 50
    user_agent: str = field(default_factory=lambda: (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ))


@dataclass
class CommentData:
    comment_id: str
    platform: str
    video_id: str
    video_title: Optional[str]
    comment_text: str
    clean_text: str
    author_name: str
    author_id: Optional[str]
    publish_time: float
    crawl_time: float
    like_count: int
    reply_count: int
    is_reply: bool
    parent_comment_id: Optional[str]
    keywords: List[str]
    raw_data: Dict


class BaseCrawler(ABC):
    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.settings = get_settings()
        self._driver = None

    @abstractmethod
    def search_by_keyword(self, keyword: str, max_videos: int = 20) -> List[str]:
        pass

    @abstractmethod
    def get_video_info(self, video_id: str) -> Dict:
        pass

    @abstractmethod
    def get_comments(self, video_id: str, max_comments: int = None) -> List[CommentData]:
        pass

    @abstractmethod
    def get_comments_generator(self, video_id: str, max_comments: int = None) -> Generator[CommentData, None, None]:
        pass

    def create_comment_data(
        self,
        video_id: str,
        comment_text: str,
        author_name: str,
        author_id: Optional[str] = None,
        video_title: Optional[str] = None,
        publish_time: Optional[float] = None,
        like_count: int = 0,
        reply_count: int = 0,
        is_reply: bool = False,
        parent_comment_id: Optional[str] = None,
        raw_data: Optional[Dict] = None
    ) -> CommentData:
        clean_text = clean_comment_text(comment_text)
        crawl_time = time.time()
        timestamp = publish_time or crawl_time
        
        from utils import extract_keywords
        keywords = extract_keywords(clean_text)
        
        comment_id = generate_comment_id(
            self.config.platform,
            video_id,
            comment_text,
            timestamp
        )
        
        return CommentData(
            comment_id=comment_id,
            platform=self.config.platform,
            video_id=video_id,
            video_title=video_title,
            comment_text=comment_text,
            clean_text=clean_text,
            author_name=author_name,
            author_id=author_id,
            publish_time=timestamp,
            crawl_time=crawl_time,
            like_count=like_count,
            reply_count=reply_count,
            is_reply=is_reply,
            parent_comment_id=parent_comment_id,
            keywords=keywords,
            raw_data=raw_data or {}
        )

    def to_dict(self, comment: CommentData) -> Dict:
        return {
            "comment_id": comment.comment_id,
            "platform": comment.platform,
            "video_id": comment.video_id,
            "video_title": comment.video_title,
            "comment_text": comment.comment_text,
            "clean_text": comment.clean_text,
            "author_name": comment.author_name,
            "author_id": comment.author_id,
            "publish_time": comment.publish_time,
            "publish_time_str": format_timestamp(comment.publish_time),
            "crawl_time": comment.crawl_time,
            "crawl_time_str": format_timestamp(comment.crawl_time),
            "like_count": comment.like_count,
            "reply_count": comment.reply_count,
            "is_reply": comment.is_reply,
            "parent_comment_id": comment.parent_comment_id,
            "keywords": comment.keywords,
            "raw_data": comment.raw_data,
            "sentiment_analyzed": False,
            "created_at": datetime.utcnow()
        }

    def close(self):
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception as e:
                logger.warning(f"Error closing driver: {e}")
            finally:
                self._driver = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
