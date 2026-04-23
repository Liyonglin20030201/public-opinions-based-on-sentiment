from typing import List, Dict, Optional, Any
from datetime import datetime
import logging

import pymongo
from pymongo import MongoClient, UpdateOne
from pymongo.errors import DuplicateKeyError

from config import get_settings
from utils import calculate_hash

logger = logging.getLogger(__name__)


class MongoDBStorage:
    def __init__(self):
        self.settings = get_settings()
        self._client = None
        self._db = None
        self._collections = {}

    @property
    def client(self) -> MongoClient:
        if self._client is None:
            self._client = MongoClient(self.settings.MONGODB_URI)
        return self._client

    @property
    def db(self) -> pymongo.database.Database:
        if self._db is None:
            self._db = self.client[self.settings.MONGODB_DB_NAME]
        return self._db

    def get_collection(self, collection_name: str) -> pymongo.collection.Collection:
        if collection_name not in self._collections:
            self._collections[collection_name] = self.db[collection_name]
            self._ensure_indexes(collection_name)
        return self._collections[collection_name]

    def _ensure_indexes(self, collection_name: str):
        collection = self.db[collection_name]
        
        if collection_name == self.settings.COLLECTION_RAW_COMMENTS:
            collection.create_index("comment_id", unique=True)
            collection.create_index("video_id")
            collection.create_index("platform")
            collection.create_index("publish_time")
            collection.create_index("crawl_time")
            collection.create_index("keywords")
            collection.create_index([("platform", pymongo.ASCENDING), ("video_id", pymongo.ASCENDING)])
        
        elif collection_name == self.settings.COLLECTION_ANALYZED_COMMENTS:
            collection.create_index("comment_id", unique=True)
            collection.create_index("sentiment_label")
            collection.create_index("sentiment_score")
            collection.create_index("analyzed_at")
            collection.create_index([("sentiment_score", pymongo.DESCENDING)])
            
            collection.create_index([("sentiment_label", pymongo.ASCENDING), ("analyzed_at", pymongo.DESCENDING)])
            collection.create_index([("platform", pymongo.ASCENDING), ("analyzed_at", pymongo.DESCENDING)])
            collection.create_index([("video_id", pymongo.ASCENDING), ("analyzed_at", pymongo.DESCENDING)])
            collection.create_index([("sentiment_label", pymongo.ASCENDING), ("platform", pymongo.ASCENDING), ("analyzed_at", pymongo.DESCENDING)])
        
        elif collection_name == self.settings.COLLECTION_ALERTS:
            collection.create_index("alert_id", unique=True)
            collection.create_index("alert_level")
            collection.create_index("created_at")
            
            collection.create_index([("is_resolved", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])
            collection.create_index([("alert_level", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])

    def save_raw_comment(self, comment_data: Dict) -> bool:
        collection = self.get_collection(self.settings.COLLECTION_RAW_COMMENTS)
        try:
            collection.update_one(
                {"comment_id": comment_data["comment_id"]},
                {"$set": comment_data, "$setOnInsert": {"created_at": datetime.utcnow()}},
                upsert=True
            )
            return True
        except DuplicateKeyError:
            return False
        except Exception as e:
            logger.error(f"Error saving raw comment: {e}")
            return False

    def save_raw_comments_batch(self, comments: List[Dict]) -> int:
        if not comments:
            return 0
        
        collection = self.get_collection(self.settings.COLLECTION_RAW_COMMENTS)
        operations = []
        
        for comment in comments:
            operations.append(
                UpdateOne(
                    {"comment_id": comment["comment_id"]},
                    {"$set": comment, "$setOnInsert": {"created_at": datetime.utcnow()}},
                    upsert=True
                )
            )
        
        try:
            result = collection.bulk_write(operations, ordered=False)
            return result.upserted_count + result.modified_count
        except Exception as e:
            logger.error(f"Error saving raw comments batch: {e}")
            return 0

    def save_analyzed_comment(self, analyzed_data: Dict) -> bool:
        collection = self.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        try:
            collection.update_one(
                {"comment_id": analyzed_data["comment_id"]},
                {"$set": analyzed_data},
                upsert=True
            )
            return True
        except DuplicateKeyError:
            return False
        except Exception as e:
            logger.error(f"Error saving analyzed comment: {e}")
            return False

    def save_analyzed_comments_batch(self, comments: List[Dict]) -> int:
        if not comments:
            return 0
        
        collection = self.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        operations = []
        
        for comment in comments:
            operations.append(
                UpdateOne(
                    {"comment_id": comment["comment_id"]},
                    {"$set": comment},
                    upsert=True
                )
            )
        
        try:
            result = collection.bulk_write(operations, ordered=False)
            return result.upserted_count + result.modified_count
        except Exception as e:
            logger.error(f"Error saving analyzed comments batch: {e}")
            return 0

    def get_raw_comments(
        self,
        video_id: Optional[str] = None,
        platform: Optional[str] = None,
        limit: int = 100,
        skip: int = 0,
        not_analyzed_only: bool = False
    ) -> List[Dict]:
        query = {}
        if video_id:
            query["video_id"] = video_id
        if platform:
            query["platform"] = platform
        if not_analyzed_only:
            query["sentiment_analyzed"] = False
        
        collection = self.get_collection(self.settings.COLLECTION_RAW_COMMENTS)
        cursor = collection.find(query).sort("crawl_time", pymongo.DESCENDING).skip(skip).limit(limit)
        return list(cursor)

    def get_analyzed_comments(
        self,
        sentiment_label: Optional[str] = None,
        platform: Optional[str] = None,
        video_id: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 100,
        skip: int = 0
    ) -> List[Dict]:
        query = {}
        if sentiment_label:
            query["sentiment_label"] = sentiment_label
        if platform:
            query["platform"] = platform
        if video_id:
            query["video_id"] = video_id
        if start_time is not None or end_time is not None:
            time_query = {}
            if start_time is not None:
                time_query["$gte"] = start_time
            if end_time is not None:
                time_query["$lte"] = end_time
            query["analyzed_at"] = time_query
        
        collection = self.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        cursor = collection.find(query).sort("analyzed_at", pymongo.DESCENDING).skip(skip).limit(limit)
        return list(cursor)

    def update_comment_analyzed(self, comment_id: str) -> bool:
        collection = self.get_collection(self.settings.COLLECTION_RAW_COMMENTS)
        result = collection.update_one(
            {"comment_id": comment_id},
            {"$set": {"sentiment_analyzed": True}}
        )
        return result.modified_count > 0

    def save_alert(self, alert_data: Dict) -> bool:
        collection = self.get_collection(self.settings.COLLECTION_ALERTS)
        try:
            collection.insert_one(alert_data)
            return True
        except Exception as e:
            logger.error(f"Error saving alert: {e}")
            return False

    def get_stats(self) -> Dict:
        raw_collection = self.get_collection(self.settings.COLLECTION_RAW_COMMENTS)
        analyzed_collection = self.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        alerts_collection = self.get_collection(self.settings.COLLECTION_ALERTS)
        
        pipeline = [
            {"$group": {
                "_id": "$sentiment_label",
                "count": {"$sum": 1},
                "avg_score": {"$avg": "$sentiment_score"}
            }}
        ]
        sentiment_stats = list(analyzed_collection.aggregate(pipeline))
        
        return {
            "raw_comments_count": raw_collection.count_documents({}),
            "analyzed_comments_count": analyzed_collection.count_documents({}),
            "alerts_count": alerts_collection.count_documents({}),
            "sentiment_distribution": {
                item["_id"]: {"count": item["count"], "avg_score": item["avg_score"]}
                for item in sentiment_stats if item["_id"]
            }
        }

    def close(self):
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db = None
            self._collections = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
