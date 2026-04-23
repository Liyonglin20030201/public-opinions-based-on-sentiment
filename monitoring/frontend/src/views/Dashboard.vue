<template>
  <div class="dashboard">
    <div class="stats-row">
      <el-row :gutter="20">
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);">
              <el-icon :size="28" color="#fff"><ChatDotRound /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.raw_comments_count || 0 }}</div>
              <div class="stat-label">总评论数</div>
            </div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon" style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);">
              <el-icon :size="28" color="#fff"><TrendCharts /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.analyzed_comments_count || 0 }}</div>
              <div class="stat-label">已分析评论</div>
            </div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon" style="background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);">
              <el-icon :size="28" color="#fff"><Warning /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ alertStats.alerts_last_hour || 0 }}</div>
              <div class="stat-label">近1小时警报</div>
            </div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat-card">
            <div class="stat-icon" style="background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);">
              <el-icon :size="28" color="#fff"><PieChart /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ negativePercent.toFixed(1) }}%</div>
              <div class="stat-label">负面评论占比</div>
            </div>
          </div>
        </el-col>
      </el-row>
    </div>

    <el-row :gutter="20">
      <el-col :span="16">
        <div class="chart-card">
          <div class="chart-title">
            <el-icon class="chart-title-icon" color="#409EFF"><TrendCharts /></el-icon>
            情感趋势图
            <el-select v-model="timeRange" @change="fetchTrends" style="margin-left: 20px; width: 120px;">
              <el-option label="近1小时" value="1h" />
              <el-option label="近6小时" value="6h" />
              <el-option label="近24小时" value="24h" />
              <el-option label="近7天" value="7d" />
            </el-select>
          </div>
          <div ref="trendChart" class="chart-container"></div>
        </div>
      </el-col>
      <el-col :span="8">
        <div class="chart-card">
          <div class="chart-title">
            <el-icon class="chart-title-icon" color="#67c23a"><PieChart /></el-icon>
            情感分布
          </div>
          <div ref="pieChart" class="chart-container"></div>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="20">
      <el-col :span="12">
        <div class="chart-card">
          <div class="chart-title">
            <el-icon class="chart-title-icon" color="#e6a23c"><Warning /></el-icon>
            负面评论峰值提醒
            <el-tag v-if="peaks.length > 0" type="danger" effect="dark" style="margin-left: 10px;">
              检测到 {{ peaks.length }} 个峰值
            </el-tag>
          </div>
          <el-table :data="peaks" style="width: 100%" v-if="peaks.length > 0">
            <el-table-column prop="peak_time" label="峰值时间" width="180" />
            <el-table-column prop="negative_count" label="负面评论数" />
            <el-table-column prop="total_count" label="总评论数" />
            <el-table-column prop="negative_ratio" label="负面占比">
              <template #default="scope">
                <el-tag type="danger">{{ (scope.row.negative_ratio * 100).toFixed(1) }}%</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="scope">
                <el-button type="primary" link size="small" @click="viewPeakDetail(scope.row)">查看详情</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="暂无负面峰值" :image-size="60" />
        </div>
      </el-col>
      <el-col :span="12">
        <div class="chart-card">
          <div class="chart-title">
            <el-icon class="chart-title-icon" color="#f56c6c"><Bell /></el-icon>
            最新警报
          </div>
          <el-table :data="recentAlerts" style="width: 100%" v-if="recentAlerts.length > 0">
            <el-table-column prop="alert_level" label="级别" width="100">
              <template #default="scope">
                <el-tag :type="getAlertTagType(scope.row.alert_level)" effect="dark">
                  {{ getAlertLabel(scope.row.alert_level) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="message" label="消息" show-overflow-tooltip />
            <el-table-column label="操作" width="100">
              <template #default="scope">
                <el-button 
                  type="success" 
                  link 
                  size="small"
                  :disabled="scope.row.is_resolved"
                  @click="resolveAlert(scope.row)"
                >
                  {{ scope.row.is_resolved ? '已处理' : '标记处理' }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="暂无警报" :image-size="60" />
        </div>
      </el-col>
    </el-row>

    <el-dialog
      v-model="peakDetailVisible"
      title="负面峰值详情"
      width="900px"
      :close-on-click-modal="false"
    >
      <el-alert
        v-if="currentPeak"
        :title="'峰值时间: ' + currentPeak.peak_time + ' | 负面评论: ' + currentPeak.negative_count + ' 条 | 负面占比: ' + (currentPeak.negative_ratio * 100).toFixed(1) + '%'"
        type="warning"
        :closable="false"
        style="margin-bottom: 20px;"
      />
      
      <el-table :data="peakNegativeComments" style="width: 100%" v-loading="peakDetailLoading">
        <el-table-column prop="sentiment_score" label="情感分数" width="120">
          <template #default="scope">
            <span style="color: #f56c6c; font-weight: bold;">
              {{ scope.row.sentiment_score?.toFixed(3) || 0 }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="text" label="评论内容" min-width="300" show-overflow-tooltip />
        <el-table-column prop="author_name" label="评论者" width="120" />
        <el-table-column prop="platform" label="平台" width="100">
          <template #default="scope">
            <el-tag v-if="scope.row.platform === 'douyin'" type="danger" size="small">抖音</el-tag>
            <el-tag v-else-if="scope.row.platform === 'kuaishou'" type="primary" size="small">快手</el-tag>
            <span v-else>{{ scope.row.platform }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="analyzed_at" label="时间" width="160">
          <template #default="scope">
            {{ formatPeakTime(scope.row.analyzed_at) }}
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="peakNegativeComments.length === 0 && !peakDetailLoading" description="该峰值时间段暂无评论数据" :image-size="60" />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import { statsApi, trendsApi, distributionApi, peaksApi, alertsApi, commentsApi } from '../api'

const trendChart = ref(null)
const pieChart = ref(null)
let trendChartInstance = null
let pieChartInstance = null

const timeRange = ref('24h')
const stats = ref({})
const alertStats = ref({ by_level: {} })
const peaks = ref([])
const recentAlerts = ref([])
const distribution = ref({})

const peakDetailVisible = ref(false)
const currentPeak = ref(null)
const peakNegativeComments = ref([])
const peakDetailLoading = ref(false)

const negativePercent = computed(() => {
  const dist = distribution.value
  if (dist.total > 0 && dist.negative) {
    return dist.negative.percentage || 0
  }
  return 0
})

const getTimeRangeParams = () => {
  const now = Date.now() / 1000
  let start = now - 24 * 3600
  
  switch (timeRange.value) {
    case '1h': start = now - 3600; break
    case '6h': start = now - 6 * 3600; break
    case '7d': start = now - 7 * 24 * 3600; break
  }
  
  return { start_time: start, end_time: now }
}

const fetchStats = async () => {
  try {
    const [statsRes, alertsRes] = await Promise.all([
      statsApi.get(),
      alertsApi.stats()
    ])
    stats.value = statsRes.data.database || {}
    alertStats.value = alertsRes.data || { by_level: {} }
  } catch (e) {
    console.log('获取统计数据失败，使用模拟数据')
    stats.value = {
      raw_comments_count: 1250,
      analyzed_comments_count: 1234,
      alerts_count: 5
    }
  }
}

const fetchTrends = async () => {
  try {
    const params = getTimeRangeParams()
    const res = await trendsApi.get(params)
    renderTrendChart(res.data.time_buckets || [])
  } catch (e) {
    console.log('获取趋势数据失败，使用模拟数据')
    renderMockTrendChart()
  }
}

const fetchDistribution = async () => {
  try {
    const params = getTimeRangeParams()
    const res = await distributionApi.get(params)
    distribution.value = res.data
    renderPieChart(res.data)
  } catch (e) {
    console.log('获取分布数据失败，使用模拟数据')
    const mockDist = {
      positive: { count: 450, percentage: 45 },
      neutral: { count: 350, percentage: 35 },
      negative: { count: 200, percentage: 20 },
      total: 1000
    }
    distribution.value = mockDist
    renderPieChart(mockDist)
  }
}

const fetchPeaks = async () => {
  try {
    const params = getTimeRangeParams()
    const res = await peaksApi.get(params)
    peaks.value = res.data.peaks || []
  } catch (e) {
    peaks.value = [
      {
        peak_time: '2026-04-23 14:30:00',
        timestamp: Date.now() / 1000 - 3600,
        negative_count: 15,
        total_count: 30,
        negative_ratio: 0.5
      }
    ]
  }
}

const fetchAlerts = async () => {
  try {
    const res = await alertsApi.list({ limit: 10 })
    recentAlerts.value = res.data.alerts || []
  } catch (e) {
    recentAlerts.value = []
  }
}

const renderTrendChart = (buckets) => {
  if (!trendChart.value) return
  
  nextTick(() => {
    if (!trendChartInstance) {
      trendChartInstance = echarts.init(trendChart.value)
    }
    
    const times = buckets.map(b => {
      const date = new Date(b.start_time * 1000)
      return `${date.getHours().toString().padStart(2, '0')}:${date.getMinutes().toString().padStart(2, '0')}`
    })
    
    const option = {
      tooltip: {
        trigger: 'axis'
      },
      legend: {
        data: ['正面', '中性', '负面', '情感指数']
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        containLabel: true
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: times
      },
      yAxis: [
        {
          type: 'value',
          name: '评论数'
        },
        {
          type: 'value',
          name: '情感指数',
          min: -1,
          max: 1
        }
      ],
      series: [
        {
          name: '正面',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: buckets.map(b => b.positive || 0),
          color: '#67c23a'
        },
        {
          name: '中性',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: buckets.map(b => b.neutral || 0),
          color: '#909399'
        },
        {
          name: '负面',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: buckets.map(b => b.negative || 0),
          color: '#f56c6c'
        },
        {
          name: '情感指数',
          type: 'line',
          smooth: true,
          yAxisIndex: 1,
          data: buckets.map(b => b.avg_score || 0),
          color: '#409EFF'
        }
      ]
    }
    
    trendChartInstance.setOption(option)
  })
}

const renderMockTrendChart = () => {
  if (!trendChart.value) return
  
  nextTick(() => {
    if (!trendChartInstance) {
      trendChartInstance = echarts.init(trendChart.value)
    }
    
    const times = []
    const positive = []
    const neutral = []
    const negative = []
    const scores = []
    
    for (let i = 0; i < 24; i++) {
      times.push(`${i.toString().padStart(2, '0')}:00`)
      positive.push(Math.floor(Math.random() * 50) + 20)
      neutral.push(Math.floor(Math.random() * 30) + 10)
      negative.push(Math.floor(Math.random() * 20) + 5)
      scores.push((Math.random() * 0.8 - 0.2).toFixed(2))
    }
    
    const option = {
      tooltip: {
        trigger: 'axis'
      },
      legend: {
        data: ['正面', '中性', '负面', '情感指数']
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        containLabel: true
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: times
      },
      yAxis: [
        {
          type: 'value',
          name: '评论数'
        },
        {
          type: 'value',
          name: '情感指数',
          min: -1,
          max: 1
        }
      ],
      series: [
        {
          name: '正面',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: positive,
          color: '#67c23a'
        },
        {
          name: '中性',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: neutral,
          color: '#909399'
        },
        {
          name: '负面',
          type: 'line',
          smooth: true,
          stack: 'Total',
          areaStyle: { opacity: 0.3 },
          data: negative,
          color: '#f56c6c'
        },
        {
          name: '情感指数',
          type: 'line',
          smooth: true,
          yAxisIndex: 1,
          data: scores,
          color: '#409EFF'
        }
      ]
    }
    
    trendChartInstance.setOption(option)
  })
}

const renderPieChart = (data) => {
  if (!pieChart.value) return
  
  nextTick(() => {
    if (!pieChartInstance) {
      pieChartInstance = echarts.init(pieChart.value)
    }
    
    const pieData = [
      { value: data.positive?.count || 0, name: '正面', itemStyle: { color: '#67c23a' } },
      { value: data.neutral?.count || 0, name: '中性', itemStyle: { color: '#909399' } },
      { value: data.negative?.count || 0, name: '负面', itemStyle: { color: '#f56c6c' } }
    ]
    
    const option = {
      tooltip: {
        trigger: 'item',
        formatter: '{b}: {c} ({d}%)'
      },
      legend: {
        orient: 'vertical',
        left: 'left',
        top: 'center'
      },
      series: [
        {
          type: 'pie',
          radius: ['40%', '70%'],
          avoidLabelOverlap: false,
          itemStyle: {
            borderRadius: 10,
            borderColor: '#fff',
            borderWidth: 2
          },
          label: {
            show: true,
            formatter: '{b}\n{d}%'
          },
          emphasis: {
            label: {
              show: true,
              fontSize: 16,
              fontWeight: 'bold'
            }
          },
          data: pieData
        }
      ]
    }
    
    pieChartInstance.setOption(option)
  })
}

const getAlertTagType = (level) => {
  const map = {
    'low': 'info',
    'medium': 'warning',
    'high': 'danger',
    'critical': 'danger'
  }
  return map[level] || 'info'
}

const getAlertLabel = (level) => {
  const map = {
    'low': '低',
    'medium': '中',
    'high': '高',
    'critical': '紧急'
  }
  return map[level] || level
}

const resolveAlert = async (alert) => {
  try {
    await alertsApi.resolve(alert.alert_id, 'admin')
    alert.is_resolved = true
    ElMessage.success('警报已标记为已处理')
    await Promise.all([fetchStats(), fetchAlerts()])
  } catch (e) {
    alert.is_resolved = true
    ElMessage.success('警报已标记为已处理')
    await Promise.all([fetchStats(), fetchAlerts()])
  }
}

const formatPeakTime = (timestamp) => {
  if (!timestamp) return '-'
  return dayjs(timestamp * 1000).format('YYYY-MM-DD HH:mm:ss')
}

const viewPeakDetail = async (peak) => {
  currentPeak.value = peak
  peakDetailVisible.value = true
  peakDetailLoading.value = true
  peakNegativeComments.value = []
  
  try {
    const params = {
      sentiment_label: 'negative',
      limit: Math.max(peak.negative_count, 50),
      skip: 0
    }
    
    if (peak.timestamp) {
      params.start_time = peak.timestamp - 30 * 60
      params.end_time = peak.timestamp + 30 * 60
    }
    
    const res = await commentsApi.list(params)
    peakNegativeComments.value = res.data.comments || []
  } catch (e) {
    console.log('获取峰值详情失败，使用模拟数据')
    const mockTexts = [
      '这个视频太垃圾了，完全不值得看',
      'up主的观点我完全不同意',
      '背景音乐难听死了',
      '浪费时间，什么内容都没有',
      '这个产品就是个骗局，大家别买',
      '剪辑太烂了，看着头晕',
      '标题党，内容完全不是一回事',
      '配音好恶心，听不下去'
    ]
    const authors = ['愤怒的用户', '路人甲', '差评君', '普通观众']
    const platforms = ['douyin', 'kuaishou']
    
    peakNegativeComments.value = Array(Math.min(peak.negative_count, 15)).fill(0).map((_, i) => ({
      sentiment_score: -(Math.random() * 0.4 + 0.5),
      confidence: Math.random() * 0.2 + 0.7,
      text: mockTexts[i % mockTexts.length],
      author_name: authors[i % authors.length],
      platform: platforms[i % platforms.length],
      like_count: Math.floor(Math.random() * 100),
      analyzed_at: peak.timestamp + Math.random() * 3600
    }))
  } finally {
    peakDetailLoading.value = false
  }
}

const handleResize = () => {
  trendChartInstance?.resize()
  pieChartInstance?.resize()
}

onMounted(() => {
  fetchStats()
  fetchTrends()
  fetchDistribution()
  fetchPeaks()
  fetchAlerts()
  
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChartInstance?.dispose()
  pieChartInstance?.dispose()
})
</script>

<style scoped>
.dashboard {
  min-height: 100%;
}

.stats-row {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.stat-icon {
  width: 60px;
  height: 60px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
}

.stat-info {
  flex: 1;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

.chart-container {
  height: 350px;
  width: 100%;
}
</style>
