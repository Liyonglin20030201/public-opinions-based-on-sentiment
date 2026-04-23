from typing import List, Dict, Optional, Tuple, Union
import re
import string
import logging
from dataclasses import dataclass

import pandas as pd
import numpy as np
import jieba
from torch.utils.data import Dataset

from utils import clean_comment_text

logger = logging.getLogger(__name__)


@dataclass
class ProcessedComment:
    original_text: str
    clean_text: str
    tokens: List[str]
    keywords: List[str]
    text_length: int
    word_count: int


class DataCleaner:
    def __init__(self):
        self.stop_words = self._load_stop_words()
        
    def _load_stop_words(self) -> set:
        default_stop_words = {
            '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
            '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
            '自己', '这', '那', '他', '她', '它', '们', '这个', '那个', '什么', '怎么',
            '为什么', '哪', '哪里', '谁', '多少', '几', '啊', '吧', '呢', '吗', '呀', '哦',
            '嗯', '哈', '哈哈', '啊啊', '哦哦', '嗯嗯', '唉', '哎', '哎呀', '哎哟',
            '可以', '能够', '会', '可能', '应该', '必须', '一定', '也许', '大概',
            '很', '非常', '特别', '太', '更', '最', '比较', '相当', '有点', '稍微',
            '了', '过', '着', '的', '地', '得', '是', '被', '把', '让', '给', '向',
            '从', '到', '在', '于', '对', '对于', '关于', '跟', '和', '与', '或',
            '还是', '以及', '而且', '但是', '然而', '不过', '如果', '假如', '即使',
            '虽然', '尽管', '因为', '所以', '因此', '于是', '然后', '还有', '另外'
        }
        return default_stop_words
    
    def clean_text(self, text: str) -> str:
        return clean_comment_text(text)
    
    def remove_stop_words(self, tokens: List[str]) -> List[str]:
        return [token for token in tokens if token not in self.stop_words and len(token) > 1]
    
    def clean_dataframe(self, df: pd.DataFrame, text_column: str = 'comment_text') -> pd.DataFrame:
        df = df.copy()
        
        df['clean_text'] = df[text_column].apply(self.clean_text)
        df = df[df['clean_text'].str.strip() != '']
        df = df.drop_duplicates(subset=['clean_text'])
        
        df['text_length'] = df['clean_text'].str.len()
        df = df[(df['text_length'] >= 2) & (df['text_length'] <= 500)]
        
        return df
    
    def clean_comment_list(self, comments: List[Dict], text_key: str = 'comment_text') -> List[Dict]:
        cleaned = []
        for comment in comments:
            text = comment.get(text_key, '')
            clean_txt = self.clean_text(text)
            if len(clean_txt) >= 2:
                cleaned_comment = comment.copy()
                cleaned_comment['clean_text'] = clean_txt
                cleaned.append(cleaned_comment)
        return cleaned


class TextPreprocessor:
    def __init__(self, data_cleaner: Optional[DataCleaner] = None):
        self.data_cleaner = data_cleaner or DataCleaner()
        self._init_jieba()
    
    def _init_jieba(self):
        jieba.setLogLevel(logging.INFO)
        jieba.initialize()
    
    def tokenize(self, text: str, remove_stop_words: bool = True) -> List[str]:
        tokens = list(jieba.cut(text, cut_all=False))
        if remove_stop_words:
            tokens = self.data_cleaner.remove_stop_words(tokens)
        return tokens
    
    def extract_keywords(self, text: str, top_k: int = 10) -> List[str]:
        tokens = self.tokenize(text)
        word_freq = {}
        for token in tokens:
            if len(token) > 1:
                word_freq[token] = word_freq.get(token, 0) + 1
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [word for word, freq in sorted_words[:top_k]]
    
    def process_single(self, text: str) -> ProcessedComment:
        clean_text = self.data_cleaner.clean_text(text)
        tokens = self.tokenize(clean_text)
        keywords = self.extract_keywords(clean_text)
        
        return ProcessedComment(
            original_text=text,
            clean_text=clean_text,
            tokens=tokens,
            keywords=keywords,
            text_length=len(clean_text),
            word_count=len(tokens)
        )
    
    def process_batch(self, texts: List[str]) -> List[ProcessedComment]:
        return [self.process_single(text) for text in texts]
    
    def process_dataframe(self, df: pd.DataFrame, text_column: str = 'comment_text') -> pd.DataFrame:
        df = df.copy()
        
        df['processed'] = df[text_column].apply(lambda x: self.process_single(x))
        
        df['tokens'] = df['processed'].apply(lambda x: x.tokens)
        df['keywords'] = df['processed'].apply(lambda x: x.keywords)
        df['word_count'] = df['processed'].apply(lambda x: x.word_count)
        
        return df


class CommentDataset(Dataset):
    def __init__(
        self,
        texts: List[str],
        labels: Optional[List[int]] = None,
        tokenizer=None,
        max_length: int = 128,
        preprocessor: Optional[TextPreprocessor] = None
    ):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.preprocessor = preprocessor or TextPreprocessor()
        
        self._preprocess_texts()
    
    def _preprocess_texts(self):
        self.processed_texts = []
        for text in self.texts:
            processed = self.preprocessor.process_single(text)
            self.processed_texts.append(processed.clean_text)
    
    def __len__(self) -> int:
        return len(self.texts)
    
    def __getitem__(self, idx: int) -> Dict:
        text = self.processed_texts[idx]
        
        if self.tokenizer:
            encoding = self.tokenizer(
                text,
                add_special_tokens=True,
                max_length=self.max_length,
                padding='max_length',
                truncation=True,
                return_attention_mask=True,
                return_tensors='pt'
            )
            
            item = {
                'input_ids': encoding['input_ids'].squeeze(0),
                'attention_mask': encoding['attention_mask'].squeeze(0),
                'text': text,
                'original_text': self.texts[idx]
            }
            
            if self.labels is not None:
                item['labels'] = self.labels[idx]
            
            return item
        
        else:
            item = {
                'text': text,
                'original_text': self.texts[idx],
                'tokens': self.preprocessor.tokenize(text)
            }
            
            if self.labels is not None:
                item['labels'] = self.labels[idx]
            
            return item


def create_label_mapping() -> Dict[str, int]:
    return {
        'negative': 0,
        'neutral': 1,
        'positive': 2
    }


def get_label_name(label_idx: int) -> str:
    mapping = {0: 'negative', 1: 'neutral', 2: 'positive'}
    return mapping.get(label_idx, 'neutral')


def load_labeled_data(
    file_path: str,
    text_column: str = 'text',
    label_column: str = 'label'
) -> Tuple[List[str], List[int]]:
    if file_path.endswith('.csv'):
        df = pd.read_csv(file_path)
    elif file_path.endswith('.xlsx') or file_path.endswith('.xls'):
        df = pd.read_excel(file_path)
    else:
        raise ValueError(f"Unsupported file format: {file_path}")
    
    texts = df[text_column].tolist()
    labels = df[label_column].tolist()
    
    label_mapping = create_label_mapping()
    if isinstance(labels[0], str):
        labels = [label_mapping.get(label.lower(), 1) for label in labels]
    
    return texts, labels


def split_dataset(
    texts: List[str],
    labels: List[int],
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    random_state: int = 42
) -> Tuple[Tuple[List[str], List[int]], Tuple[List[str], List[int]], Tuple[List[str], List[int]]]:
    assert abs(train_ratio + val_ratio + test_ratio - 1.0) < 1e-6, "Ratios must sum to 1.0"
    
    np.random.seed(random_state)
    indices = np.random.permutation(len(texts))
    
    train_end = int(len(texts) * train_ratio)
    val_end = train_end + int(len(texts) * val_ratio)
    
    train_idx = indices[:train_end]
    val_idx = indices[train_end:val_end]
    test_idx = indices[val_end:]
    
    train_data = ([texts[i] for i in train_idx], [labels[i] for i in train_idx])
    val_data = ([texts[i] for i in val_idx], [labels[i] for i in val_idx])
    test_data = ([texts[i] for i in test_idx], [labels[i] for i in test_idx])
    
    return train_data, val_data, test_data
