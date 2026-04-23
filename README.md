# 基于情感分析的短视频评论数据挖掘与舆情监测系统

一个完整的短视频评论数据采集、情感分析与舆情监测系统，支持抖音/快手平台。

## 项目架构

```
public-opinions-based-on-sentiment/
├── config/                    # 全局配置
│   ├── __init__.py
│   └── settings.py           # 环境变量配置
├── data_crawler/             # 数据采集模块
│   ├── crawlers/
│   │   ├── __init__.py
│   │   ├── douyin_crawler.py    # 抖音爬虫
│   │   └── kuaishou_crawler.py  # 快手爬虫
│   ├── __init__.py
│   ├── base_crawler.py       # 爬虫基类
│   └── storage.py            # MongoDB存储
├── sentiment_analysis/       # 情感分析模块
│   ├── model/
│   │   ├── __init__.py
│   │   └── sentiment_classifier.py  # BERT情感分类模型
│   ├── __init__.py
│   ├── data_preprocessing.py # 数据清洗、jieba分词
│   └── finetune.py           # 模型微调
├── mq/                        # RabbitMQ消息队列
│   ├── __init__.py
│   ├── publisher.py          # 消息发布者
│   └── consumer.py           # 消息消费者
├── monitoring/               # 舆情监测模块
│   ├── backend/              # Flask后端
│   │   ├── __init__.py
│   │   ├── app.py            # Flask应用入口
│   │   ├── routes.py         # API路由
│   │   ├── models.py         # 数据模型
│   │   └── alert.py          # 负面评论报警
│   └── frontend/             # Vue3前端
│       ├── src/
│       │   ├── api/          # API接口
│       │   ├── views/        # 页面视图
│       │   │   ├── Dashboard.vue   # 仪表盘
│       │   │   ├── Comments.vue    # 评论详情
│       │   │   ├── Alerts.vue      # 警报管理
│       │   │   └── Analysis.vue    # 情感分析
│       │   ├── App.vue
│       │   └── main.js
│       ├── package.json
│       ├── vite.config.js
│       └── index.html
├── utils/                    # 工具函数
│   ├── __init__.py
│   └── helpers.py
├── scripts/                  # 运行脚本
│   ├── __init__.py
│   ├── start_crawler.py      # 数据采集脚本
│   ├── start_analysis.py     # 情感分析脚本
│   └── start_monitor.py      # 舆情监测服务
├── Pipfile                   # pipenv依赖管理
├── .env.example              # 环境变量示例
└── README.md
```

## 技术栈

### 后端 (Python 3.9+)
- **数据采集**: requests + Selenium (动态加载)
- **数据存储**: MongoDB
- **情感分析**: PyTorch + transformers (bert-base-chinese)
- **数据处理**: pandas + jieba (分词)
- **消息队列**: RabbitMQ + pika
- **Web框架**: Flask

### 前端 (Vue 3)
- **框架**: Vue 3 + Vite
- **UI组件**: Element Plus
- **图表**: ECharts
- **HTTP客户端**: axios
- **时间处理**: dayjs

## 核心功能

### 1. 数据采集模块
- 支持抖音、快手双平台
- 按关键词搜索视频
- 按视频ID采集评论
- Selenium动态加载评论
- MongoDB持久化存储

### 2. 情感分析模块
- bert-base-chinese预训练模型
- 支持模型微调(Finetune)到短视频评论数据
- 三分类: 正面 / 中性 / 负面
- 情感强度分数计算 (-1.0 ~ 1.0)
- 置信度输出

### 3. 消息队列模块
- RabbitMQ异步消息处理
- 三个核心队列:
  - `raw_comments_queue`: 原始评论
  - `analyzed_comments_queue`: 分析后评论
  - `alerts_queue`: 警报消息

### 4. 舆情监测后端 (Flask API)
- RESTful API设计
- 情感趋势查询
- 情感分布统计
- 负面峰值检测
- 警报管理
- 在线情感分析

### 5. 前端展示 (Vue 3 + ECharts)
- **仪表盘**: 统计概览、情感趋势图、情感分布饼图
- **负面峰值提醒**: 实时检测并显示负面评论峰值
- **时间范围筛选**: 支持按时间范围查询
- **评论详情表格**: 支持情感标签筛选、平台筛选
- **警报管理**: 警报列表、级别区分、处理状态标记
- **情感分析页面**: 单文本/批量文本情感分析

## 安装与配置

### 环境要求
- Python >= 3.9
- MongoDB >= 4.4
- RabbitMQ >= 3.9
- Node.js >= 16
- Chrome/Chromium (Selenium所需)

### 步骤1: 克隆项目
```bash
git clone <repository-url>
cd public-opinions-based-on-sentiment
```

### 步骤2: 配置Python环境
```bash
# 安装pipenv (如果未安装)
pip install pipenv

# 创建虚拟环境并安装依赖
pipenv install

# 激活虚拟环境
pipenv shell
```

### 步骤3: 配置环境变量
```bash
# 复制环境变量示例
cp .env.example .env

# 编辑.env文件，配置MongoDB、RabbitMQ等连接信息
```

### 步骤4: 安装前端依赖
```bash
cd monitoring/frontend
npm install
```

### 步骤5: 启动服务

#### 方式一: 分别启动各模块

```bash
# 1. 启动MongoDB (确保已安装并运行)
# 2. 启动RabbitMQ (确保已安装并运行)

# 3. 启动舆情监测后端服务
python scripts/start_monitor.py --port 5000

# 4. 启动前端开发服务器 (新开终端)
cd monitoring/frontend
npm run dev

# 5. 启动情感分析消息消费者 (新开终端)
python scripts/start_analysis.py --mq-consumer

# 6. 生成示例测试数据 (新开终端)
python scripts/start_crawler.py --sample
```

#### 方式二: 直接使用示例数据测试

```bash
# 启动后端服务
python scripts/start_monitor.py --debug

# 启动前端 (另一终端)
cd monitoring/frontend && npm run dev

# 访问 http://localhost:3000 查看前端
# 访问 http://localhost:5000/api/health 验证后端
```

## API接口

### 健康检查
```
GET /api/health
```

### 统计数据
```
GET /api/stats
```

### 评论列表
```
GET /api/comments
Query参数:
- sentiment_label: 情感标签 (positive/neutral/negative)
- platform: 平台 (douyin/kuaishou)
- start_time: 开始时间戳
- end_time: 结束时间戳
- limit: 返回数量
- skip: 跳过数量
```

### 情感趋势
```
GET /api/trends
Query参数:
- start_time: 开始时间戳
- end_time: 结束时间戳
- interval_minutes: 时间间隔分钟数
- platform: 平台筛选
```

### 情感分布
```
GET /api/distribution
```

### 负面峰值
```
GET /api/peaks
```

### 警报列表
```
GET /api/alerts
```

### 处理警报
```
POST /api/alerts/:alert_id/resolve
```

### 在线情感分析
```
POST /api/analyze
Body: { "text": "待分析的文本", "comment_id": "可选" }
```

### 批量情感分析
```
POST /api/analyze/batch
Body: { "texts": ["文本1", "文本2", ...], "comment_ids": [...] }
```

## 脚本使用说明

### 数据采集脚本
```bash
# 生成示例数据
python scripts/start_crawler.py --sample

# 按视频ID采集 (抖音)
python scripts/start_crawler.py -p douyin -v 视频ID --max-comments 100

# 按关键词搜索采集 (快手)
python scripts/start_crawler.py -p kuaishou -k 科技 --max-videos 20

# 禁用无头模式 (显示浏览器)
python scripts/start_crawler.py --no-headless ...

# 仅采集不发送到MQ
python scripts/start_crawler.py --no-mq ...
```

### 情感分析脚本
```bash
# 批量分析数据库中待处理的评论
python scripts/start_analysis.py --batch --limit 1000

# 启动消息队列消费者模式
python scripts/start_analysis.py --mq-consumer

# 模型微调
python scripts/start_analysis.py \
    --finetune \
    --data-file ./data/train.csv \
    --output-path ./models/finetuned.pt \
    --epochs 4 \
    --batch-size 16
```

### 舆情监测脚本
```bash
# 启动Flask服务
python scripts/start_monitor.py --port 5000 --debug

# 同时启动MQ消费者
python scripts/start_monitor.py --mq-consumer

# 仅启动MQ消费者
python scripts/start_monitor.py --mq-only
```

## 模型微调说明

### 训练数据格式
CSV/Excel文件需包含以下列:
- `text`: 评论文本
- `label`: 情感标签 (positive/neutral/negative 或 2/1/0)

### 微调命令
```bash
python scripts/start_analysis.py \
    --finetune \
    --data-file ./data/train_data.csv \
    --output-path ./models/my_model.pt \
    --epochs 5 \
    --batch-size 32
```

## 前端开发

```bash
cd monitoring/frontend

# 开发模式
npm run dev

# 构建生产版本
npm run build

# 预览生产版本
npm run preview
```

## 架构流程图

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  数据采集模块    │ ──► │  RabbitMQ消息   │ ──► │  情感分析模块   │
│ (爬虫+存储)      │     │    队列         │     │ (BERT模型)      │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                              │                            │
                              ▼                            ▼
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   前端展示       │ ◄── │  Flask后端API   │ ◄── │  MongoDB存储    │
│ (Vue3+ECharts)  │     │   (舆情监测)     │     │ (评论+分析结果)  │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

## 注意事项

1. **反爬策略**: 抖音/快手有反爬机制，真实场景需要处理验证码、代理IP等
2. **模型性能**: 首次加载BERT模型需要下载，建议预下载到本地
3. **GPU加速**: 情感分析建议使用GPU，CPU模式会较慢
4. **消息持久化**: RabbitMQ队列配置为持久化，确保消息不丢失

## License

MIT License
