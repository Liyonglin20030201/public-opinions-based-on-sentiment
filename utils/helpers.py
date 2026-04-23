import hashlib
import time
import json
import re
import jieba
from datetime import datetime
from typing import List, Optional, Callable, Any
import functools


def generate_comment_id(platform: str, video_id: str, comment_text: str, timestamp: float = None) -> str:
    ts = timestamp or time.time()
    content = f"{platform}:{video_id}:{comment_text}:{ts}"
    return hashlib.md5(content.encode('utf-8')).hexdigest()


def format_timestamp(timestamp: float = None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    ts = timestamp or time.time()
    return datetime.fromtimestamp(ts).strftime(fmt)


def clean_comment_text(text: str) -> str:
    if not text:
        return ""
    text = text.strip()
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'http[s]?://\S+', '', text)
    text = re.sub(r'@\w+', '', text)
    text = re.sub(r'#\w+#', '', text)
    text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9，。！？、；：""''（）\s]', '', text)
    return text.strip()


def extract_keywords(text: str, top_k: int = 10) -> List[str]:
    if not text:
        return []
    words = jieba.lcut(text)
    stop_words = set(['的', '是', '了', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这', '那', '他', '她', '它'])
    word_freq = {}
    for word in words:
        if len(word) > 1 and word not in stop_words:
            word_freq[word] = word_freq.get(word, 0) + 1
    sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
    return [word for word, freq in sorted_words[:top_k]]


def safe_json_loads(json_str: str, default: Any = None) -> Any:
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        return default


def retry_on_failure(max_retries: int = 3, delay: float = 1.0, exceptions: tuple = (Exception,)):
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        time.sleep(delay * (attempt + 1))
            raise last_exception
        return wrapper
    return decorator


def ensure_list(data: Any) -> List:
    if data is None:
        return []
    if isinstance(data, list):
        return data
    return [data]


def calculate_hash(data: Any) -> str:
    if isinstance(data, dict):
        data = json.dumps(data, sort_keys=True)
    elif not isinstance(data, str):
        data = str(data)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()
