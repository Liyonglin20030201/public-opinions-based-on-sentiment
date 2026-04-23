from typing import List, Dict, Optional, Union
from dataclasses import dataclass
from enum import Enum
import os
import logging

import torch
import torch.nn as nn
from transformers import (
    BertTokenizer,
    BertForSequenceClassification,
    AdamW,
    get_linear_schedule_with_warmup
)
import numpy as np

from config import get_settings
from sentiment_analysis.data_preprocessing import TextPreprocessor

logger = logging.getLogger(__name__)


class SentimentLabel(Enum):
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    POSITIVE = "positive"


@dataclass
class SentimentResult:
    comment_id: str
    text: str
    clean_text: str
    sentiment_label: SentimentLabel
    sentiment_label_str: str
    sentiment_score: float
    probabilities: Dict[str, float]
    tokens: List[str]
    keywords: List[str]
    analyzed_at: float
    confidence: float
    
    def to_dict(self) -> Dict:
        return {
            "comment_id": self.comment_id,
            "text": self.text,
            "clean_text": self.clean_text,
            "sentiment_label": self.sentiment_label_str,
            "sentiment_score": self.sentiment_score,
            "probabilities": self.probabilities,
            "tokens": self.tokens,
            "keywords": self.keywords,
            "analyzed_at": self.analyzed_at,
            "confidence": self.confidence,
            "is_negative_alert": self.sentiment_score <= -0.5 and self.confidence > 0.7
        }


class BertForSentimentClassification(nn.Module):
    def __init__(self, model_name: str, num_labels: int = 3, dropout_rate: float = 0.1):
        super().__init__()
        self.num_labels = num_labels
        
        self.bert = BertForSequenceClassification.from_pretrained(
            model_name,
            num_labels=num_labels,
            output_attentions=False,
            output_hidden_states=False
        )
        
        self.dropout = nn.Dropout(dropout_rate)
        self.classifier = nn.Linear(self.bert.config.hidden_size, num_labels)
        
    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        labels: Optional[torch.Tensor] = None
    ) -> Dict[str, torch.Tensor]:
        outputs = self.bert.bert(
            input_ids=input_ids,
            attention_mask=attention_mask
        )
        
        pooled_output = outputs.pooler_output
        pooled_output = self.dropout(pooled_output)
        logits = self.classifier(pooled_output)
        
        result = {"logits": logits}
        
        if labels is not None:
            loss_fct = nn.CrossEntropyLoss()
            loss = loss_fct(logits.view(-1, self.num_labels), labels.view(-1))
            result["loss"] = loss
        
        return result


class SentimentClassifier:
    def __init__(
        self,
        model_name: Optional[str] = None,
        model_path: Optional[str] = None,
        device: Optional[str] = None,
        max_length: int = 128
    ):
        self.settings = get_settings()
        self.model_name = model_name or self.settings.BERT_MODEL_NAME
        self.model_path = model_path or self.settings.MODEL_SAVE_PATH
        self.max_length = max_length
        
        if device is None:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
        
        logger.info(f"Using device: {self.device}")
        
        self.tokenizer = None
        self.model = None
        self.preprocessor = TextPreprocessor()
        
        self._load_model()
    
    def _load_model(self):
        logger.info(f"Loading tokenizer: {self.model_name}")
        self.tokenizer = BertTokenizer.from_pretrained(self.model_name)
        
        logger.info(f"Loading model: {self.model_name}")
        
        if self.model_path and os.path.exists(self.model_path):
            logger.info(f"Loading fine-tuned model from: {self.model_path}")
            self.model = BertForSentimentClassification(self.model_name, num_labels=3)
            self.model.load_state_dict(torch.load(self.model_path, map_location=self.device))
        else:
            logger.info("Using base BERT model (not fine-tuned)")
            self.model = BertForSentimentClassification(self.model_name, num_labels=3)
        
        self.model.to(self.device)
        self.model.eval()
        
        logger.info("Model loaded successfully")
    
    def _predict_batch(self, texts: List[str]) -> List[Dict]:
        if not texts:
            return []
        
        encodings = self.tokenizer(
            texts,
            add_special_tokens=True,
            max_length=self.max_length,
            padding=True,
            truncation=True,
            return_attention_mask=True,
            return_tensors='pt'
        )
        
        input_ids = encodings['input_ids'].to(self.device)
        attention_mask = encodings['attention_mask'].to(self.device)
        
        with torch.no_grad():
            outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)
            logits = outputs['logits']
            
            probs = torch.softmax(logits, dim=1)
            predictions = torch.argmax(logits, dim=1)
        
        results = []
        for i in range(len(texts)):
            pred_idx = predictions[i].item()
            prob_list = probs[i].tolist()
            
            sentiment_score = self._calculate_sentiment_score(pred_idx, prob_list)
            
            label_map = {0: SentimentLabel.NEGATIVE, 1: SentimentLabel.NEUTRAL, 2: SentimentLabel.POSITIVE}
            label = label_map[pred_idx]
            
            results.append({
                "label": label,
                "label_idx": pred_idx,
                "score": sentiment_score,
                "probabilities": {
                    "negative": prob_list[0],
                    "neutral": prob_list[1],
                    "positive": prob_list[2]
                },
                "confidence": max(prob_list)
            })
        
        return results
    
    def _calculate_sentiment_score(self, label_idx: int, probabilities: List[float]) -> float:
        if label_idx == 0:
            return -probabilities[0]
        elif label_idx == 2:
            return probabilities[2]
        else:
            neutral_prob = probabilities[1]
            pos_vs_neg = probabilities[2] - probabilities[0]
            return pos_vs_neg * (1 - neutral_prob)
    
    def analyze(self, text: str, comment_id: str = "") -> SentimentResult:
        import time
        
        processed = self.preprocessor.process_single(text)
        
        predictions = self._predict_batch([processed.clean_text])
        pred = predictions[0]
        
        return SentimentResult(
            comment_id=comment_id,
            text=text,
            clean_text=processed.clean_text,
            sentiment_label=pred["label"],
            sentiment_label_str=pred["label"].value,
            sentiment_score=pred["score"],
            probabilities=pred["probabilities"],
            tokens=processed.tokens,
            keywords=processed.keywords,
            analyzed_at=time.time(),
            confidence=pred["confidence"]
        )
    
    def analyze_batch(self, texts: List[str], comment_ids: Optional[List[str]] = None) -> List[SentimentResult]:
        import time
        
        if comment_ids is None:
            comment_ids = [""] * len(texts)
        
        processed_list = [self.preprocessor.process_single(text) for text in texts]
        clean_texts = [p.clean_text for p in processed_list]
        
        predictions = self._predict_batch(clean_texts)
        
        results = []
        for i, (text, processed, pred) in enumerate(zip(texts, processed_list, predictions)):
            results.append(SentimentResult(
                comment_id=comment_ids[i],
                text=text,
                clean_text=processed.clean_text,
                sentiment_label=pred["label"],
                sentiment_label_str=pred["label"].value,
                sentiment_score=pred["score"],
                probabilities=pred["probabilities"],
                tokens=processed.tokens,
                keywords=processed.keywords,
                analyzed_at=time.time(),
                confidence=pred["confidence"]
            ))
        
        return results
    
    def analyze_comment_data(self, comment_dict: Dict) -> Dict:
        text = comment_dict.get('clean_text') or comment_dict.get('comment_text', '')
        comment_id = comment_dict.get('comment_id', '')
        
        result = self.analyze(text, comment_id)
        result_dict = result.to_dict()
        
        result_dict.update({
            "video_id": comment_dict.get('video_id'),
            "platform": comment_dict.get('platform'),
            "video_title": comment_dict.get('video_title'),
            "author_name": comment_dict.get('author_name'),
            "author_id": comment_dict.get('author_id'),
            "publish_time": comment_dict.get('publish_time'),
            "crawl_time": comment_dict.get('crawl_time'),
            "like_count": comment_dict.get('like_count'),
            "reply_count": comment_dict.get('reply_count'),
            "raw_data": comment_dict.get('raw_data', {})
        })
        
        return result_dict
    
    def analyze_comments_batch(self, comments: List[Dict]) -> List[Dict]:
        if not comments:
            return []
        
        texts = []
        comment_ids = []
        for comment in comments:
            text = comment.get('clean_text') or comment.get('comment_text', '')
            texts.append(text)
            comment_ids.append(comment.get('comment_id', ''))
        
        results = self.analyze_batch(texts, comment_ids)
        
        analyzed_comments = []
        for comment, result in zip(comments, results):
            result_dict = result.to_dict()
            result_dict.update({
                "video_id": comment.get('video_id'),
                "platform": comment.get('platform'),
                "video_title": comment.get('video_title'),
                "author_name": comment.get('author_name'),
                "author_id": comment.get('author_id'),
                "publish_time": comment.get('publish_time'),
                "crawl_time": comment.get('crawl_time'),
                "like_count": comment.get('like_count'),
                "reply_count": comment.get('reply_count'),
                "raw_data": comment.get('raw_data', {})
            })
            analyzed_comments.append(result_dict)
        
        return analyzed_comments
    
    def save_model(self, path: str):
        torch.save(self.model.state_dict(), path)
        logger.info(f"Model saved to: {path}")
    
    def load_model(self, path: str):
        self.model.load_state_dict(torch.load(path, map_location=self.device))
        self.model.to(self.device)
        self.model.eval()
        logger.info(f"Model loaded from: {path}")
