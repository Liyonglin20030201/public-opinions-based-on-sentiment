<template>
  <div class="analysis-page">
    <el-row :gutter="20">
      <el-col :span="12">
        <el-card class="input-card">
          <template #header>
            <span class="card-title">
              <el-icon><Edit /></el-icon>
              情感分析
            </span>
          </template>
          
          <el-form :model="analysisForm" label-position="top">
            <el-form-item label="输入文本">
              <el-input
                v-model="analysisForm.text"
                type="textarea"
                :rows="6"
                placeholder="请输入要分析的中文文本..."
                maxlength="500"
                show-word-limit
              />
            </el-form-item>
            
            <el-form-item>
              <el-button type="primary" @click="analyzeText" :loading="analyzing">
                <el-icon><TrendCharts /></el-icon>
                开始分析
              </el-button>
              <el-button @click="clearForm">清空</el-button>
              <el-button type="success" @click="loadSampleData">
                <el-icon><Document /></el-icon>
                加载示例
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>

        <el-card class="batch-card" style="margin-top: 20px;">
          <template #header>
            <span class="card-title">
              <el-icon><List /></el-icon>
              批量分析
            </span>
          </template>
          
          <el-form label-position="top">
            <el-form-item label="多条文本（每行一条）">
              <el-input
                v-model="batchTexts"
                type="textarea"
                :rows="8"
                placeholder="请输入多条文本，每行一条..."
              />
            </el-form-item>
            
            <el-form-item>
              <el-button type="primary" @click="analyzeBatch" :loading="batchAnalyzing">
                批量分析
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card v-if="analysisResult" class="result-card">
          <template #header>
            <span class="card-title">
              <el-icon><DataAnalysis /></el-icon>
              分析结果
            </span>
          </template>
          
          <div class="result-summary">
            <div class="sentiment-badge">
              <el-avatar
                :size="80"
                :style="{ backgroundColor: getSentimentBgColor(analysisResult.sentiment_label) }"
              >
                <el-icon :size="40" color="#fff">
                  <Smile v-if="analysisResult.sentiment_label === 'positive'" />
                  <Meh v-else-if="analysisResult.sentiment_label === 'neutral'" />
                  <Frown v-else />
                </el-icon>
              </el-avatar>
              <div class="sentiment-info">
                <el-tag
                  :type="getSentimentTagType(analysisResult.sentiment_label)"
                  effect="dark"
                  size="large"
                >
                  {{ getSentimentLabel(analysisResult.sentiment_label) }}
                </el-tag>
                <div class="score-display">
                  <span class="score-label">情感分数:</span>
                  <span
                    class="score-value"
                    :class="{
                      'positive': analysisResult.sentiment_score > 0,
                      'negative': analysisResult.sentiment_score < 0
                    }"
                  >
                    {{ analysisResult.sentiment_score.toFixed(3) }}
                  </span>
                </div>
                <div class="confidence-display">
                  <span>置信度: {{ (analysisResult.confidence * 100).toFixed(1) }}%</span>
                </div>
              </div>
            </div>
          </div>
          
          <el-divider />
          
          <div class="probability-section">
            <h4>情感概率分布</h4>
            <div ref="probabilityChart" class="probability-chart"></div>
          </div>
          
          <el-divider />
          
          <div class="keywords-section">
            <h4>关键词提取</h4>
            <div class="keywords-list">
              <el-tag
                v-for="(keyword, index) in analysisResult.keywords"
                :key="index"
                class="keyword-tag"
                :type="index % 3 === 0 ? 'primary' : index % 3 === 1 ? 'success' : 'warning'"
              >
                {{ keyword }}
              </el-tag>
              <el-empty v-if="!analysisResult.keywords || analysisResult.keywords.length === 0" description="无关键词" :image-size="60" />
            </div>
          </div>
        </el-card>

        <el-card v-else class="result-card">
          <template #header>
            <span class="card-title">
              <el-icon><DataAnalysis /></el-icon>
              分析结果
            </span>
          </template>
          <el-empty description="请输入文本并点击分析" :image-size="100">
            <el-button type="primary" @click="loadSampleData">加载示例</el-button>
          </el-empty>
        </el-card>

        <el-card v-if="batchResults.length > 0" class="batch-result-card" style="margin-top: 20px;">
          <template #header>
            <span class="card-title">
              <el-icon><List /></el-icon>
              批量分析结果 ({{ batchResults.length }})
            </span>
          </template>
          
          <el-table :data="batchResults" stripe style="width: 100%">
            <el-table-column prop="index" label="#" width="60" />
            <el-table-column prop="sentiment_label" label="情感" width="100">
              <template #default="scope">
                <el-tag :type="getSentimentTagType(scope.row.sentiment_label)" effect="dark" size="small">
                  {{ getSentimentLabel(scope.row.sentiment_label) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="sentiment_score" label="情感分数" width="120">
              <template #default="scope">
                <span
                  :class="{
                    'text-positive': scope.row.sentiment_score > 0,
                    'text-negative': scope.row.sentiment_score < 0
                  }"
                >
                  {{ scope.row.sentiment_score.toFixed(3) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="text" label="文本" show-overflow-tooltip />
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, watch, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { analysisApi } from '../api'

const analysisForm = reactive({
  text: ''
})

const batchTexts = ref('')
const analyzing = ref(false)
const batchAnalyzing = ref(false)
const analysisResult = ref(null)
const batchResults = ref([])
const probabilityChart = ref(null)
let chartInstance = null

const sampleTexts = [
  '这个视频太精彩了，学到了很多新知识，感谢分享！',
  '一般般吧，感觉没什么特别的内容，浪费时间了',
  '支持支持！up主讲得很好，继续加油！',
  '这个产品太差了，完全不值这个价格，大家千万别买',
  '背景音乐很好听，画面也很美，点赞！'
]

const getSentimentTagType = (label) => {
  const map = {
    'positive': 'success',
    'neutral': 'info',
    'negative': 'danger'
  }
  return map[label] || 'info'
}

const getSentimentLabel = (label) => {
  const map = {
    'positive': '正面',
    'neutral': '中性',
    'negative': '负面'
  }
  return map[label] || label
}

const getSentimentBgColor = (label) => {
  const map = {
    'positive': '#67c23a',
    'neutral': '#909399',
    'negative': '#f56c6c'
  }
  return map[label] || '#909399'
}

const renderProbabilityChart = (probabilities) => {
  if (!probabilityChart.value) return
  
  nextTick(() => {
    if (!chartInstance) {
      chartInstance = echarts.init(probabilityChart.value)
    }
    
    const data = [
      { value: probabilities.positive * 100, name: '正面', itemStyle: { color: '#67c23a' } },
      { value: probabilities.neutral * 100, name: '中性', itemStyle: { color: '#909399' } },
      { value: probabilities.negative * 100, name: '负面', itemStyle: { color: '#f56c6c' } }
    ]
    
    const option = {
      tooltip: {
        trigger: 'item',
        formatter: '{b}: {c}% ({d}%)'
      },
      series: [
        {
          type: 'pie',
          radius: ['50%', '80%'],
          center: ['50%', '50%'],
          avoidLabelOverlap: false,
          itemStyle: {
            borderRadius: 8,
            borderColor: '#fff',
            borderWidth: 2
          },
          label: {
            show: true,
            position: 'outside',
            formatter: '{b}\n{c}%'
          },
          data: data
        }
      ]
    }
    
    chartInstance.setOption(option)
  })
}

const analyzeText = async () => {
  if (!analysisForm.text.trim()) {
    ElMessage.warning('请输入要分析的文本')
    return
  }
  
  analyzing.value = true
  
  try {
    const res = await analysisApi.analyze(analysisForm.text)
    analysisResult.value = res.data
    renderProbabilityChart(res.data.probabilities)
    ElMessage.success('分析完成')
  } catch (e) {
    console.log('API调用失败，使用模拟数据')
    const mockResult = generateMockResult(analysisForm.text)
    analysisResult.value = mockResult
    renderProbabilityChart(mockResult.probabilities)
    ElMessage.success('分析完成（使用模拟数据）')
  } finally {
    analyzing.value = false
  }
}

const analyzeBatch = async () => {
  if (!batchTexts.value.trim()) {
    ElMessage.warning('请输入要分析的文本')
    return
  }
  
  const texts = batchTexts.value.split('\n').filter(t => t.trim())
  if (texts.length === 0) {
    ElMessage.warning('请输入至少一条文本')
    return
  }
  
  batchAnalyzing.value = true
  
  try {
    const res = await analysisApi.analyzeBatch(texts)
    batchResults.value = res.data.results.map((r, i) => ({
      index: i + 1,
      ...r
    }))
    ElMessage.success(`批量分析完成，共 ${batchResults.value.length} 条`)
  } catch (e) {
    console.log('API调用失败，使用模拟数据')
    batchResults.value = texts.map((text, i) => ({
      index: i + 1,
      ...generateMockResult(text)
    }))
    ElMessage.success(`批量分析完成，共 ${batchResults.value.length} 条（使用模拟数据）`)
  } finally {
    batchAnalyzing.value = false
  }
}

const generateMockResult = (text) => {
  const labels = ['positive', 'neutral', 'negative']
  const label = labels[Math.floor(Math.random() * labels.length)]
  
  let score = 0
  let probabilities = {}
  
  if (label === 'positive') {
    score = Math.random() * 0.5 + 0.5
    probabilities = {
      positive: 0.7 + Math.random() * 0.2,
      neutral: 0.15 + Math.random() * 0.1,
      negative: 0.05 + Math.random() * 0.1
    }
  } else if (label === 'negative') {
    score = -(Math.random() * 0.5 + 0.5)
    probabilities = {
      positive: 0.05 + Math.random() * 0.1,
      neutral: 0.15 + Math.random() * 0.1,
      negative: 0.7 + Math.random() * 0.2
    }
  } else {
    score = (Math.random() - 0.5) * 0.3
    probabilities = {
      positive: 0.2 + Math.random() * 0.2,
      neutral: 0.5 + Math.random() * 0.3,
      negative: 0.1 + Math.random() * 0.2
    }
  }
  
  const total = probabilities.positive + probabilities.neutral + probabilities.negative
  probabilities.positive = probabilities.positive / total
  probabilities.neutral = probabilities.neutral / total
  probabilities.negative = probabilities.negative / total
  
  const keywords = extractKeywords(text)
  
  return {
    text: text,
    clean_text: text,
    sentiment_label: label,
    sentiment_score: score,
    confidence: Math.max(probabilities.positive, probabilities.neutral, probabilities.negative),
    probabilities: probabilities,
    keywords: keywords,
    tokens: keywords
  }
}

const extractKeywords = (text) => {
  const stopWords = ['的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '这', '那', '太', '很', '也', '吗', '呢', '吧']
  const words = text.split(/[，。！？、；：""''（）\s]+/).filter(w => w.length >= 2 && !stopWords.includes(w))
  return words.slice(0, 5)
}

const clearForm = () => {
  analysisForm.text = ''
  analysisResult.value = null
  batchResults.value = []
  if (chartInstance) {
    chartInstance.clear()
  }
}

const loadSampleData = () => {
  analysisForm.text = sampleTexts[Math.floor(Math.random() * sampleTexts.length)]
}

watch(analysisResult, (newVal) => {
  if (newVal && newVal.probabilities) {
    nextTick(() => {
      renderProbabilityChart(newVal.probabilities)
    })
  }
})
</script>

<style scoped>
.analysis-page {
  min-height: 100%;
}

.card-title {
  font-size: 16px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}

.input-card, .result-card, .batch-card, .batch-result-card {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.result-summary {
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 20px 0;
}

.sentiment-badge {
  display: flex;
  align-items: center;
  gap: 30px;
}

.sentiment-info {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.score-display {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score-label {
  color: #909399;
  font-size: 14px;
}

.score-value {
  font-size: 24px;
  font-weight: bold;
}

.score-value.positive {
  color: #67c23a;
}

.score-value.negative {
  color: #f56c6c;
}

.confidence-display {
  color: #606266;
  font-size: 14px;
}

.probability-section h4,
.keywords-section h4 {
  margin-bottom: 15px;
  color: #303133;
  font-size: 15px;
}

.probability-chart {
  height: 200px;
  width: 100%;
}

.keywords-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.keyword-tag {
  margin: 0;
}

.text-positive {
  color: #67c23a;
  font-weight: bold;
}

.text-negative {
  color: #f56c6c;
  font-weight: bold;
}
</style>
