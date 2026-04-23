from typing import List, Dict, Optional, Tuple, Callable
from dataclasses import dataclass
import os
import logging
import time

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torch.optim import AdamW
from transformers import get_linear_schedule_with_warmup
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    classification_report,
    confusion_matrix
)

from config import get_settings
from sentiment_analysis.data_preprocessing import (
    CommentDataset,
    TextPreprocessor,
    split_dataset,
    load_labeled_data
)
from sentiment_analysis.model.sentiment_classifier import (
    BertForSentimentClassification,
    SentimentClassifier
)

logger = logging.getLogger(__name__)


@dataclass
class TrainingConfig:
    epochs: int = 4
    batch_size: int = 16
    learning_rate: float = 2e-5
    warmup_ratio: float = 0.1
    weight_decay: float = 0.01
    max_grad_norm: float = 1.0
    early_stopping_patience: int = 2
    model_save_path: Optional[str] = None
    log_every_n_steps: int = 10
    eval_every_n_steps: int = 50


@dataclass
class TrainingMetrics:
    epoch: int
    step: int
    train_loss: float
    eval_loss: float
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    classification_report: Optional[str] = None
    confusion_matrix: Optional[np.ndarray] = None


class ModelFinetuner:
    def __init__(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
        max_length: int = 128
    ):
        self.settings = get_settings()
        self.model_name = model_name or self.settings.BERT_MODEL_NAME
        self.max_length = max_length
        
        if device is None:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
        
        logger.info(f"Using device: {self.device}")
        
        self.model = None
        self.tokenizer = None
        self.preprocessor = TextPreprocessor()
        
        self._init_model()
    
    def _init_model(self):
        from transformers import BertTokenizer
        
        logger.info(f"Initializing model for fine-tuning: {self.model_name}")
        
        self.tokenizer = BertTokenizer.from_pretrained(self.model_name)
        self.model = BertForSentimentClassification(self.model_name, num_labels=3)
        self.model.to(self.device)
        
        logger.info("Model initialized successfully")
    
    def prepare_dataloaders(
        self,
        train_texts: List[str],
        train_labels: List[int],
        val_texts: Optional[List[str]] = None,
        val_labels: Optional[List[int]] = None,
        test_texts: Optional[List[str]] = None,
        test_labels: Optional[List[int]] = None,
        batch_size: int = 16
    ) -> Tuple[DataLoader, Optional[DataLoader], Optional[DataLoader]]:
        
        train_dataset = CommentDataset(
            train_texts, train_labels, self.tokenizer, self.max_length, self.preprocessor
        )
        train_loader = DataLoader(
            train_dataset,
            batch_size=batch_size,
            shuffle=True,
            num_workers=0
        )
        
        val_loader = None
        if val_texts and val_labels:
            val_dataset = CommentDataset(
                val_texts, val_labels, self.tokenizer, self.max_length, self.preprocessor
            )
            val_loader = DataLoader(
                val_dataset,
                batch_size=batch_size,
                shuffle=False,
                num_workers=0
            )
        
        test_loader = None
        if test_texts and test_labels:
            test_dataset = CommentDataset(
                test_texts, test_labels, self.tokenizer, self.max_length, self.preprocessor
            )
            test_loader = DataLoader(
                test_dataset,
                batch_size=batch_size,
                shuffle=False,
                num_workers=0
            )
        
        logger.info(f"Prepared dataloaders: train={len(train_dataset)}, "
                   f"val={len(val_dataset) if val_loader else 0}, "
                   f"test={len(test_dataset) if test_loader else 0}")
        
        return train_loader, val_loader, test_loader
    
    def prepare_dataloaders_from_file(
        self,
        file_path: str,
        text_column: str = 'text',
        label_column: str = 'label',
        batch_size: int = 16,
        train_ratio: float = 0.7,
        val_ratio: float = 0.15,
        test_ratio: float = 0.15
    ) -> Tuple[DataLoader, Optional[DataLoader], Optional[DataLoader]]:
        
        texts, labels = load_labeled_data(file_path, text_column, label_column)
        train_data, val_data, test_data = split_dataset(
            texts, labels, train_ratio, val_ratio, test_ratio
        )
        
        return self.prepare_dataloaders(
            train_data[0], train_data[1],
            val_data[0], val_data[1],
            test_data[0], test_data[1],
            batch_size
        )
    
    def train(
        self,
        train_loader: DataLoader,
        val_loader: Optional[DataLoader] = None,
        config: Optional[TrainingConfig] = None
    ) -> List[TrainingMetrics]:
        
        if config is None:
            config = TrainingConfig()
        
        num_training_steps = len(train_loader) * config.epochs
        num_warmup_steps = int(num_training_steps * config.warmup_ratio)
        
        optimizer = AdamW(
            self.model.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay
        )
        
        scheduler = get_linear_schedule_with_warmup(
            optimizer,
            num_warmup_steps=num_warmup_steps,
            num_training_steps=num_training_steps
        )
        
        logger.info(f"Starting training: epochs={config.epochs}, batch_size={config.batch_size}")
        logger.info(f"Total training steps: {num_training_steps}, warmup steps: {num_warmup_steps}")
        
        metrics_history = []
        best_eval_loss = float('inf')
        early_stopping_counter = 0
        global_step = 0
        
        for epoch in range(config.epochs):
            self.model.train()
            total_train_loss = 0
            epoch_step = 0
            
            logger.info(f"Starting epoch {epoch + 1}/{config.epochs}")
            
            for batch in train_loader:
                global_step += 1
                epoch_step += 1
                
                input_ids = batch['input_ids'].to(self.device)
                attention_mask = batch['attention_mask'].to(self.device)
                labels = batch['labels'].to(self.device)
                
                self.model.zero_grad()
                
                outputs = self.model(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    labels=labels
                )
                
                loss = outputs['loss']
                total_train_loss += loss.item()
                
                loss.backward()
                
                nn.utils.clip_grad_norm_(self.model.parameters(), config.max_grad_norm)
                
                optimizer.step()
                scheduler.step()
                
                if global_step % config.log_every_n_steps == 0:
                    avg_loss = total_train_loss / epoch_step
                    logger.info(f"Step {global_step}: train_loss={avg_loss:.4f}")
                
                if val_loader and global_step % config.eval_every_n_steps == 0:
                    eval_metrics = self.evaluate(val_loader)
                    logger.info(f"Evaluation at step {global_step}: "
                               f"loss={eval_metrics.eval_loss:.4f}, "
                               f"accuracy={eval_metrics.accuracy:.4f}, "
                               f"f1={eval_metrics.f1_score:.4f}")
                    
                    if eval_metrics.eval_loss < best_eval_loss:
                        best_eval_loss = eval_metrics.eval_loss
                        early_stopping_counter = 0
                        
                        if config.model_save_path:
                            self.save_model(config.model_save_path)
                    else:
                        early_stopping_counter += 1
                        if early_stopping_counter >= config.early_stopping_patience:
                            logger.info("Early stopping triggered")
                            return metrics_history
            
            avg_train_loss = total_train_loss / len(train_loader)
            
            if val_loader:
                epoch_metrics = self.evaluate(val_loader)
                epoch_metrics.epoch = epoch + 1
                epoch_metrics.step = global_step
                epoch_metrics.train_loss = avg_train_loss
                metrics_history.append(epoch_metrics)
                
                logger.info(f"Epoch {epoch + 1} completed: "
                           f"train_loss={avg_train_loss:.4f}, "
                           f"eval_loss={epoch_metrics.eval_loss:.4f}, "
                           f"accuracy={epoch_metrics.accuracy:.4f}, "
                           f"f1={epoch_metrics.f1_score:.4f}")
                
                if epoch_metrics.eval_loss < best_eval_loss:
                    best_eval_loss = epoch_metrics.eval_loss
                    early_stopping_counter = 0
                    
                    if config.model_save_path:
                        self.save_model(config.model_save_path)
                else:
                    early_stopping_counter += 1
                    if early_stopping_counter >= config.early_stopping_patience:
                        logger.info("Early stopping triggered")
                        break
            else:
                logger.info(f"Epoch {epoch + 1} completed: train_loss={avg_train_loss:.4f}")
        
        logger.info("Training completed")
        return metrics_history
    
    def evaluate(self, data_loader: DataLoader) -> TrainingMetrics:
        self.model.eval()
        
        total_eval_loss = 0
        all_preds = []
        all_labels = []
        
        with torch.no_grad():
            for batch in data_loader:
                input_ids = batch['input_ids'].to(self.device)
                attention_mask = batch['attention_mask'].to(self.device)
                labels = batch['labels'].to(self.device)
                
                outputs = self.model(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    labels=labels
                )
                
                loss = outputs['loss']
                total_eval_loss += loss.item()
                
                logits = outputs['logits']
                preds = torch.argmax(logits, dim=1)
                
                all_preds.extend(preds.cpu().numpy())
                all_labels.extend(labels.cpu().numpy())
        
        avg_eval_loss = total_eval_loss / len(data_loader)
        
        all_preds = np.array(all_preds)
        all_labels = np.array(all_labels)
        
        accuracy = accuracy_score(all_labels, all_preds)
        precision, recall, f1, _ = precision_recall_fscore_support(
            all_labels, all_preds, average='weighted'
        )
        
        return TrainingMetrics(
            epoch=0,
            step=0,
            train_loss=0.0,
            eval_loss=avg_eval_loss,
            accuracy=accuracy,
            precision=precision,
            recall=recall,
            f1_score=f1,
            classification_report=classification_report(all_labels, all_preds, target_names=['negative', 'neutral', 'positive']),
            confusion_matrix=confusion_matrix(all_labels, all_preds)
        )
    
    def test(self, test_loader: DataLoader) -> TrainingMetrics:
        logger.info("Running final test evaluation")
        metrics = self.evaluate(test_loader)
        
        logger.info("\n" + "=" * 50)
        logger.info("Test Results:")
        logger.info(f"  Loss: {metrics.eval_loss:.4f}")
        logger.info(f"  Accuracy: {metrics.accuracy:.4f}")
        logger.info(f"  Precision: {metrics.precision:.4f}")
        logger.info(f"  Recall: {metrics.recall:.4f}")
        logger.info(f"  F1 Score: {metrics.f1_score:.4f}")
        
        if metrics.classification_report:
            logger.info("\nClassification Report:")
            logger.info(metrics.classification_report)
        
        if metrics.confusion_matrix is not None:
            logger.info("\nConfusion Matrix:")
            logger.info(str(metrics.confusion_matrix))
        
        logger.info("=" * 50)
        
        return metrics
    
    def save_model(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        torch.save(self.model.state_dict(), path)
        logger.info(f"Model saved to: {path}")
    
    def load_model(self, path: str):
        self.model.load_state_dict(torch.load(path, map_location=self.device))
        self.model.to(self.device)
        logger.info(f"Model loaded from: {path}")
    
    def to_sentiment_classifier(self) -> SentimentClassifier:
        classifier = SentimentClassifier(
            model_name=self.model_name,
            device=self.device,
            max_length=self.max_length
        )
        classifier.model = self.model
        classifier.tokenizer = self.tokenizer
        return classifier


def run_training_pipeline(
    data_file: str,
    model_output_path: str,
    text_column: str = 'text',
    label_column: str = 'label',
    epochs: int = 4,
    batch_size: int = 16
) -> Tuple[ModelFinetuner, List[TrainingMetrics]]:
    
    config = TrainingConfig(
        epochs=epochs,
        batch_size=batch_size,
        model_save_path=model_output_path
    )
    
    finetuner = ModelFinetuner()
    
    train_loader, val_loader, test_loader = finetuner.prepare_dataloaders_from_file(
        data_file, text_column, label_column, batch_size
    )
    
    metrics = finetuner.train(train_loader, val_loader, config)
    
    if test_loader:
        finetuner.test(test_loader)
    
    return finetuner, metrics
