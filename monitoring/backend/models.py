from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import time

from config import get_settings
from data_crawler.storage import MongoDBStorage


class SentimentTrend:
    def __init__(self):
        self.settings = get_settings()
        self.storage = MongoDBStorage()
    
    def get_sentiment_over_time(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        interval_minutes: int = 60,
        platform: Optional[str] = None
    ) -> Dict[str, Any]:
        if start_time is None:
            start_time = time.time() - (24 * 3600)
        if end_time is None:
            end_time = time.time()
        
        collection = self.storage.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        
        query = {
            "analyzed_at": {"$gte": start_time, "$lte": end_time}
        }
        if platform:
            query["platform"] = platform
        
        pipeline = [
            {"$match": query},
            {"$project": {
                "analyzed_at": 1,
                "sentiment_label": 1,
                "sentiment_score": 1
            }},
            {"$sort": {"analyzed_at": 1}}
        ]
        
        results = list(collection.aggregate(pipeline))
        
        time_buckets = self._bucket_by_time(
            results, start_time, end_time, interval_minutes
        )
        
        return {
            "start_time": start_time,
            "end_time": end_time,
            "interval_minutes": interval_minutes,
            "time_buckets": time_buckets,
            "total_comments": len(results)
        }
    
    def _bucket_by_time(
        self,
        data: List[Dict],
        start_time: float,
        end_time: float,
        interval_minutes: int
    ) -> List[Dict[str, Any]]:
        buckets = []
        interval_seconds = interval_minutes * 60
        
        current_time = start_time
        while current_time <= end_time:
            bucket_end = current_time + interval_seconds
            
            bucket_data = {
                "start_time": current_time,
                "end_time": bucket_end,
                "start_time_str": self._format_time(current_time),
                "end_time_str": self._format_time(bucket_end),
                "count": 0,
                "positive": 0,
                "neutral": 0,
                "negative": 0,
                "avg_score": 0.0,
                "scores": []
            }
            
            for item in data:
                item_time = item.get("analyzed_at", 0)
                if current_time <= item_time < bucket_end:
                    bucket_data["count"] += 1
                    label = item.get("sentiment_label", "neutral")
                    score = item.get("sentiment_score", 0.0)
                    
                    if label == "positive":
                        bucket_data["positive"] += 1
                    elif label == "negative":
                        bucket_data["negative"] += 1
                    else:
                        bucket_data["neutral"] += 1
                    
                    bucket_data["scores"].append(score)
            
            if bucket_data["scores"]:
                bucket_data["avg_score"] = sum(bucket_data["scores"]) / len(bucket_data["scores"])
            
            del bucket_data["scores"]
            buckets.append(bucket_data)
            
            current_time = bucket_end
        
        return buckets
    
    def _format_time(self, timestamp: float) -> str:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
    
    def get_sentiment_distribution(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        platform: Optional[str] = None
    ) -> Dict[str, Any]:
        if start_time is None:
            start_time = time.time() - (24 * 3600)
        if end_time is None:
            end_time = time.time()
        
        collection = self.storage.get_collection(self.settings.COLLECTION_ANALYZED_COMMENTS)
        
        query = {
            "analyzed_at": {"$gte": start_time, "$lte": end_time}
        }
        if platform:
            query["platform"] = platform
        
        pipeline = [
            {"$match": query},
            {"$group": {
                "_id": "$sentiment_label",
                "count": {"$sum": 1},
                "avg_score": {"$avg": "$sentiment_score"}
            }}
        ]
        
        results = list(collection.aggregate(pipeline))
        
        distribution = {
            "positive": {"count": 0, "avg_score": 0.0, "percentage": 0.0},
            "neutral": {"count": 0, "avg_score": 0.0, "percentage": 0.0},
            "negative": {"count": 0, "avg_score": 0.0, "percentage": 0.0},
            "total": 0
        }
        
        for result in results:
            label = result["_id"]
            if label in distribution:
                distribution[label]["count"] = result["count"]
                distribution[label]["avg_score"] = result["avg_score"]
                distribution["total"] += result["count"]
        
        if distribution["total"] > 0:
            for label in ["positive", "neutral", "negative"]:
                distribution[label]["percentage"] = (
                    distribution[label]["count"] / distribution["total"] * 100
                )
        
        return distribution
    
    def get_peak_detection(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        threshold_multiplier: float = 2.0
    ) -> List[Dict[str, Any]]:
        trend_data = self.get_sentiment_over_time(
            start_time, end_time, interval_minutes=15
        )
        
        buckets = trend_data.get("time_buckets", [])
        if not buckets:
            return []
        
        negative_counts = [b["negative"] for b in buckets]
        total_counts = [b["count"] for b in buckets]
        
        avg_negative_ratio = 0
        if sum(total_counts) > 0:
            avg_negative_ratio = sum(negative_counts) / sum(total_counts)
        
        peaks = []
        for i, bucket in enumerate(buckets):
            if bucket["count"] > 0:
                negative_ratio = bucket["negative"] / bucket["count"]
                if negative_ratio >= avg_negative_ratio * threshold_multiplier and bucket["negative"] >= 3:
                    peaks.append({
                        "peak_time": bucket["start_time_str"],
                        "timestamp": bucket["start_time"],
                        "negative_count": bucket["negative"],
                        "total_count": bucket["count"],
                        "negative_ratio": negative_ratio,
                        "avg_score": bucket["avg_score"],
                        "is_peak": True
                    })
        
        return peaks
    
    def close(self):
        self.storage.close()
