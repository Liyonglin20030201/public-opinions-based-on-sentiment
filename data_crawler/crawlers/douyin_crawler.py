from typing import List, Dict, Optional, Generator
import time
import json
import re
import logging
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from data_crawler.base_crawler import BaseCrawler, CrawlerConfig, CommentData
from utils import retry_on_failure

logger = logging.getLogger(__name__)


class DouyinCrawler(BaseCrawler):
    def __init__(self, config: Optional[CrawlerConfig] = None):
        if config is None:
            config = CrawlerConfig(platform="douyin")
        super().__init__(config)
        
        self.base_url = "https://www.douyin.com"
        self.api_url = "https://www.douyin.com/aweme/v1/web"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": config.user_agent,
            "Referer": "https://www.douyin.com/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        
        self._init_selenium()

    def _init_selenium(self):
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from webdriver_manager.chrome import ChromeDriverManager
            
            options = Options()
            if self.config.headless:
                options.add_argument("--headless")
            options.add_argument("--disable-gpu")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument(f"user-agent={self.config.user_agent}")
            options.add_argument("--window-size=1920,1080")
            
            if self.settings.CHROME_DRIVER_PATH:
                service = Service(self.settings.CHROME_DRIVER_PATH)
            else:
                service = Service(ChromeDriverManager().install())
            
            self._driver = webdriver.Chrome(service=service, options=options)
            self._driver.implicitly_wait(self.config.timeout)
            
            logger.info("Selenium driver initialized successfully for Douyin")
        except Exception as e:
            logger.warning(f"Failed to initialize Selenium: {e}. Some features may be limited.")
            self._driver = None

    @retry_on_failure(max_retries=3, delay=1.0)
    def search_by_keyword(self, keyword: str, max_videos: int = 20) -> List[str]:
        video_ids = []
        
        if self._driver:
            try:
                search_url = f"https://www.douyin.com/search/{keyword}?type=video"
                self._driver.get(search_url)
                time.sleep(self.config.scroll_pause_time * 2)
                
                last_height = self._driver.execute_script("return document.body.scrollHeight")
                scroll_count = 0
                
                while len(video_ids) < max_videos and scroll_count < self.config.scroll_limit:
                    self._driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(self.config.scroll_pause_time)
                    
                    page_source = self._driver.page_source
                    new_ids = self._extract_video_ids_from_html(page_source)
                    for vid in new_ids:
                        if vid not in video_ids:
                            video_ids.append(vid)
                    
                    new_height = self._driver.execute_script("return document.body.scrollHeight")
                    if new_height == last_height:
                        break
                    last_height = new_height
                    scroll_count += 1
                
                logger.info(f"Found {len(video_ids)} videos for keyword: {keyword}")
                return video_ids[:max_videos]
                
            except Exception as e:
                logger.error(f"Error searching by keyword with Selenium: {e}")
        
        return video_ids

    def _extract_video_ids_from_html(self, html: str) -> List[str]:
        video_ids = []
        
        patterns = [
            r'video/(\d+)',
            r'aweme/(\d+)',
            r'video_id["\']?[:=]\s*["\'](\d+)["\']',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, html)
            for match in matches:
                if match.isdigit() and len(match) >= 10:
                    video_ids.append(match)
        
        return list(set(video_ids))

    @retry_on_failure(max_retries=3, delay=1.0)
    def get_video_info(self, video_id: str) -> Dict:
        info = {
            "video_id": video_id,
            "platform": "douyin",
            "title": "",
            "author": "",
            "play_count": 0,
            "like_count": 0,
            "comment_count": 0,
            "share_count": 0
        }
        
        if self._driver:
            try:
                video_url = f"https://www.douyin.com/video/{video_id}"
                self._driver.get(video_url)
                time.sleep(self.config.scroll_pause_time)
                
                page_source = self._driver.page_source
                soup = BeautifulSoup(page_source, 'lxml')
                
                title_elem = soup.find('meta', {'property': 'og:title'})
                if title_elem and title_elem.get('content'):
                    info["title"] = title_elem.get('content')
                
                json_patterns = [
                    r'<script id="RENDER_DATA" type="application/json">([^<]+)</script>',
                    r'<script type="application/json"[^>]*>([^<]+)</script>',
                ]
                
                for pattern in json_patterns:
                    match = re.search(pattern, page_source)
                    if match:
                        try:
                            import urllib.parse
                            json_str = urllib.parse.unquote(match.group(1))
                            data = json.loads(json_str)
                            
                            info.update(self._extract_video_info_from_json(data))
                        except Exception as e:
                            logger.debug(f"Error parsing JSON: {e}")
                
            except Exception as e:
                logger.error(f"Error getting video info: {e}")
        
        return info

    def _extract_video_info_from_json(self, data: Dict) -> Dict:
        info = {}
        
        def recursive_search(obj, keys):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k in keys:
                        return v
                    result = recursive_search(v, keys)
                    if result is not None:
                        return result
            elif isinstance(obj, list):
                for item in obj:
                    result = recursive_search(item, keys)
                    if result is not None:
                        return result
            return None
        
        title = recursive_search(data, ['title', 'desc', 'description'])
        if title:
            info["title"] = title
        
        author = recursive_search(data, ['nickname', 'author_name', 'author'])
        if author:
            info["author"] = author
        
        stats_keys = {
            "like_count": ['digg_count', 'like_count', 'like_cnt'],
            "comment_count": ['comment_count', 'comment_cnt'],
            "share_count": ['share_count', 'share_cnt'],
            "play_count": ['play_count', 'play_cnt', 'view_count']
        }
        
        for info_key, possible_keys in stats_keys.items():
            value = recursive_search(data, possible_keys)
            if value is not None:
                info[info_key] = value
        
        return info

    def get_comments(self, video_id: str, max_comments: int = None) -> List[CommentData]:
        return list(self.get_comments_generator(video_id, max_comments))

    def get_comments_generator(self, video_id: str, max_comments: int = None) -> Generator[CommentData, None, None]:
        max_count = max_comments or self.config.max_comments
        comments_collected = 0
        
        video_info = self.get_video_info(video_id)
        video_title = video_info.get("title", "")
        
        if self._driver:
            try:
                video_url = f"https://www.douyin.com/video/{video_id}"
                self._driver.get(video_url)
                time.sleep(self.config.scroll_pause_time * 2)
                
                last_height = self._driver.execute_script(
                    "return document.querySelector('section[data-e2e=\"comment-list\"]')?.scrollHeight || 0"
                )
                scroll_count = 0
                
                seen_comments = set()
                
                while comments_collected < max_count and scroll_count < self.config.scroll_limit:
                    self._driver.execute_script(
                        "var el = document.querySelector('section[data-e2e=\"comment-list\"]'); if(el) el.scrollTop = el.scrollHeight;"
                    )
                    time.sleep(self.config.scroll_pause_time)
                    
                    page_source = self._driver.page_source
                    comments_from_page = self._parse_comments_from_page(
                        page_source, video_id, video_title, seen_comments
                    )
                    
                    for comment in comments_from_page:
                        if comments_collected >= max_count:
                            break
                        yield comment
                        comments_collected += 1
                    
                    new_height = self._driver.execute_script(
                        "return document.querySelector('section[data-e2e=\"comment-list\"]')?.scrollHeight || 0"
                    )
                    
                    if new_height == last_height:
                        break
                    last_height = new_height
                    scroll_count += 1
                    
                    time.sleep(self.config.request_delay)
                
                logger.info(f"Collected {comments_collected} comments for video: {video_id}")
                
            except Exception as e:
                logger.error(f"Error collecting comments: {e}")

    def _parse_comments_from_page(
        self, 
        html: str, 
        video_id: str, 
        video_title: str,
        seen_comments: set
    ) -> List[CommentData]:
        comments = []
        soup = BeautifulSoup(html, 'lxml')
        
        comment_patterns = [
            r'"comments"\s*:\s*(\[[^\]]+\])',
            r'"comment_list"\s*:\s*(\[[^\]]+\])',
            r'"data"\s*:\s*(\[[^\]]+\])',
        ]
        
        for pattern in comment_patterns:
            matches = re.findall(pattern, html)
            for match in matches:
                try:
                    data = json.loads(match)
                    if isinstance(data, list):
                        for item in data:
                            comment = self._parse_single_comment_json(item, video_id, video_title)
                            if comment and comment.comment_id not in seen_comments:
                                seen_comments.add(comment.comment_id)
                                comments.append(comment)
                except Exception as e:
                    logger.debug(f"Error parsing comment JSON: {e}")
        
        comment_divs = soup.find_all('div', {'class': lambda x: x and 'comment' in x.lower()})
        for div in comment_divs:
            try:
                comment = self._parse_single_comment_html(div, video_id, video_title)
                if comment and comment.comment_id not in seen_comments:
                    seen_comments.add(comment.comment_id)
                    comments.append(comment)
            except Exception as e:
                logger.debug(f"Error parsing comment HTML: {e}")
        
        return comments

    def _parse_single_comment_json(self, data: Dict, video_id: str, video_title: str) -> Optional[CommentData]:
        try:
            text = data.get('text', '') or data.get('content', '') or data.get('msg', '')
            if not text:
                return None
            
            author_name = data.get('nickname', '') or data.get('user_name', '') or data.get('author', '')
            author_id = data.get('user_id', '') or data.get('uid', '')
            
            create_time = data.get('create_time', 0) or data.get('time', 0)
            if isinstance(create_time, str):
                import time as time_module
                try:
                    create_time = time_module.mktime(time_module.strptime(create_time, "%Y-%m-%d %H:%M:%S"))
                except:
                    create_time = 0
            
            like_count = data.get('digg_count', 0) or data.get('like_count', 0) or 0
            reply_count = data.get('reply_comment_total', 0) or data.get('reply_count', 0) or 0
            
            return self.create_comment_data(
                video_id=video_id,
                comment_text=text,
                author_name=str(author_name),
                author_id=str(author_id) if author_id else None,
                video_title=video_title,
                publish_time=float(create_time) if create_time else None,
                like_count=int(like_count) if like_count else 0,
                reply_count=int(reply_count) if reply_count else 0,
                is_reply=False,
                raw_data=data
            )
        except Exception as e:
            logger.debug(f"Error parsing comment: {e}")
            return None

    def _parse_single_comment_html(self, element, video_id: str, video_title: str) -> Optional[CommentData]:
        try:
            text_elements = element.find_all(['p', 'span', 'div'], text=True)
            text = ' '.join([elem.get_text(strip=True) for elem in text_elements if elem.get_text(strip=True)])
            
            if not text or len(text) < 2:
                return None
            
            author_elem = element.find(['a', 'span'], {'class': lambda x: x and 'name' in x.lower() or 'author' in x.lower()})
            author_name = author_elem.get_text(strip=True) if author_elem else "Unknown"
            
            return self.create_comment_data(
                video_id=video_id,
                comment_text=text,
                author_name=author_name,
                video_title=video_title,
                raw_data={"source": "html"}
            )
        except Exception as e:
            logger.debug(f"Error parsing HTML comment: {e}")
            return None

    def generate_sample_comments(self, video_id: str, count: int = 10) -> List[CommentData]:
        sample_comments = [
            ("这个视频太精彩了！", "用户A", 100, 5),
            ("讲得很好，学到了很多", "用户B", 50, 2),
            ("不太喜欢这个风格", "用户C", 10, 0),
            ("支持支持！继续加油", "用户D", 80, 3),
            ("看不懂，谁能解释一下", "用户E", 5, 1),
            ("太棒了，收藏了", "用户F", 150, 10),
            ("感觉一般般吧", "用户G", 20, 1),
            ("强烈推荐！值得一看", "用户H", 200, 15),
            ("浪费时间，没什么内容", "用户I", 3, 0),
            ("非常有用，谢谢分享", "用户J", 120, 8),
            ("哈哈哈笑死我了", "用户K", 75, 4),
            ("这个观点我不同意", "用户L", 15, 2),
            ("看完收获很大", "用户M", 90, 6),
            ("背景音乐不错", "用户N", 40, 1),
            ("up主说得对", "用户O", 60, 3),
        ]
        
        import random
        selected = random.sample(sample_comments, min(count, len(sample_comments)))
        
        return [
            self.create_comment_data(
                video_id=video_id,
                comment_text=text,
                author_name=author,
                video_title=f"Sample Video - {video_id}",
                like_count=likes,
                reply_count=replies,
                raw_data={"source": "sample"}
            )
            for text, author, likes, replies in selected
        ]
