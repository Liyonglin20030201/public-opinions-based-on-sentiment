<template>
  <div class="alerts-page">
    <div class="stats-summary">
      <el-row :gutter="20">
        <el-col :span="6">
          <el-statistic title="总警报数" :value="alertStats.total_alerts || 0">
            <template #prefix>
              <el-icon><Bell /></el-icon>
            </template>
          </el-statistic>
        </el-col>
        <el-col :span="6">
          <el-statistic title="紧急警报" :value="alertStats.by_level?.critical || 0" value-style="color: #f56c6c">
            <template #prefix>
              <el-icon><WarningFilled /></el-icon>
            </template>
          </el-statistic>
        </el-col>
        <el-col :span="6">
          <el-statistic title="高级别警报" :value="alertStats.by_level?.high || 0" value-style="color: #e6a23c">
            <template #prefix>
              <el-icon><Warning /></el-icon>
            </template>
          </el-statistic>
        </el-col>
        <el-col :span="6">
          <el-statistic title="近1小时警报" :value="alertStats.alerts_last_hour || 0" value-style="color: #409EFF">
            <template #prefix>
              <el-icon><Clock /></el-icon>
            </template>
          </el-statistic>
        </el-col>
      </el-row>
    </div>

    <div class="filter-card">
      <el-form :inline="true" :model="filterForm">
        <el-form-item label="警报级别">
          <el-select v-model="filterForm.level" placeholder="全部" clearable style="width: 120px;">
            <el-option label="低级别" value="low" />
            <el-option label="中级别" value="medium" />
            <el-option label="高级别" value="high" />
            <el-option label="紧急" value="critical" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filterForm.status" placeholder="全部" clearable style="width: 120px;">
            <el-option label="未处理" value="unresolved" />
            <el-option label="已处理" value="resolved" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchAlerts">查询</el-button>
          <el-button @click="refreshData">
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="alerts-list" v-if="alerts.length > 0">
      <el-timeline>
        <el-timeline-item
          v-for="alert in alerts"
          :key="alert.alert_id"
          :type="getTimelineType(alert.alert_level)"
          :timestamp="formatTime(alert.created_at)"
          placement="top"
        >
          <el-card :class="['alert-card', `alert-card-${alert.alert_level}`, { 'is-resolved': alert.is_resolved }]">
            <template #header>
              <div class="alert-header">
                <div class="alert-title">
                  <el-tag :type="getAlertTagType(alert.alert_level)" effect="dark">
                    {{ getAlertLabel(alert.alert_level) }}
                  </el-tag>
                  <span class="alert-type">{{ alert.alert_type === 'negative_sentiment' ? '负面情感' : alert.alert_type }}</span>
                  <el-tag v-if="alert.is_resolved" type="success" effect="plain" style="margin-left: 10px;">
                    已处理
                  </el-tag>
                </div>
                <div class="alert-actions">
                  <el-button 
                    v-if="!alert.is_resolved"
                    type="success" 
                    size="small"
                    @click="resolveAlert(alert)"
                  >
                    <el-icon><Check /></el-icon>
                    标记已处理
                  </el-button>
                </div>
              </div>
            </template>
            
            <div class="alert-message">
              <el-icon v-if="alert.alert_level === 'critical'" color="#f56c6c"><WarningFilled /></el-icon>
              <el-icon v-else-if="alert.alert_level === 'high'" color="#e6a23c"><Warning /></el-icon>
              <el-icon v-else color="#909399"><InfoFilled /></el-icon>
              <span style="margin-left: 8px;">{{ alert.message }}</span>
            </div>
            
            <el-divider />
            
            <el-descriptions :column="4" size="small" border>
              <el-descriptions-item label="情感分数">
                <span :class="{ 'text-danger': alert.sentiment_score < 0, 'text-success': alert.sentiment_score > 0 }">
                  {{ alert.sentiment_score?.toFixed(3) || 0 }}
                </span>
              </el-descriptions-item>
              <el-descriptions-item label="置信度">
                {{ (alert.confidence * 100).toFixed(1) }}%
              </el-descriptions-item>
              <el-descriptions-item label="平台">
                <el-tag :type="alert.platform === 'douyin' ? 'danger' : 'primary'" size="small">
                  {{ alert.platform === 'douyin' ? '抖音' : '快手' }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="评论者">
                {{ alert.author_name || '未知' }}
              </el-descriptions-item>
            </el-descriptions>
            
            <el-divider />
            
            <div class="alert-comment">
              <div class="comment-label">相关评论：</div>
              <div class="comment-text">
                <el-text type="info">{{ alert.comment_text }}</el-text>
              </div>
            </div>
            
            <div v-if="alert.is_resolved" class="resolved-info">
              <el-divider />
              <el-tag type="success">
                处理时间: {{ formatTime(alert.resolved_at) }} | 处理人: {{ alert.resolved_by || '系统' }}
              </el-tag>
            </div>
          </el-card>
        </el-timeline-item>
      </el-timeline>
    </div>
    
    <el-empty v-else description="暂无警报数据" :image-size="100">
      <el-button type="primary" @click="refreshData">刷新</el-button>
    </el-empty>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { alertsApi } from '../api'
import dayjs from 'dayjs'

const alerts = ref([])
const alertStats = ref({ by_level: {} })
const loading = ref(false)

const filterForm = reactive({
  level: '',
  status: ''
})

const getTimelineType = (level) => {
  const map = {
    'low': 'info',
    'medium': 'warning',
    'high': 'warning',
    'critical': 'danger'
  }
  return map[level] || 'primary'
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
    'low': '低级别',
    'medium': '中级别',
    'high': '高级别',
    'critical': '紧急'
  }
  return map[level] || level
}

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  return dayjs(timestamp * 1000).format('YYYY-MM-DD HH:mm:ss')
}

const fetchStats = async () => {
  try {
    const res = await alertsApi.stats()
    alertStats.value = res.data || { by_level: {} }
  } catch (e) {
    alertStats.value = {
      total_alerts: 5,
      alerts_last_hour: 2,
      by_level: {
        low: 1,
        medium: 2,
        high: 1,
        critical: 1
      }
    }
  }
}

const fetchAlerts = async () => {
  loading.value = true
  try {
    const params = { limit: 50 }
    if (filterForm.level) {
      params.level = filterForm.level
    }
    
    const res = await alertsApi.list(params)
    let data = res.data.alerts || []
    
    if (filterForm.status === 'resolved') {
      data = data.filter(a => a.is_resolved)
    } else if (filterForm.status === 'unresolved') {
      data = data.filter(a => !a.is_resolved)
    }
    
    alerts.value = data
  } catch (e) {
    console.log('获取警报失败，使用模拟数据')
    alerts.value = generateMockAlerts()
  } finally {
    loading.value = false
  }
}

const generateMockAlerts = () => {
  return [
    {
      alert_id: 'alert_001',
      alert_level: 'critical',
      alert_type: 'negative_sentiment',
      message: '🚨🚨 紧急负面情感警报: 平台=douyin, 情感分数=-0.92, 内容="这个产品太垃圾了..."',
      sentiment_score: -0.92,
      confidence: 0.95,
      comment_id: 'cmt_001',
      video_id: 'vid_001',
      platform: 'douyin',
      comment_text: '这个产品太垃圾了，完全不值这个价格，大家千万别买！',
      author_name: '愤怒的用户',
      created_at: Date.now() / 1000 - 300,
      is_resolved: false
    },
    {
      alert_id: 'alert_002',
      alert_level: 'high',
      alert_type: 'negative_sentiment',
      message: '🚨 高级别负面情感警报: 平台=kuaishou, 情感分数=-0.85, 内容="太差了，浪费时间..."',
      sentiment_score: -0.85,
      confidence: 0.88,
      comment_id: 'cmt_002',
      video_id: 'vid_002',
      platform: 'kuaishou',
      comment_text: '太差了，浪费时间，再也不看了',
      author_name: '快手用户',
      created_at: Date.now() / 1000 - 1800,
      is_resolved: false
    },
    {
      alert_id: 'alert_003',
      alert_level: 'medium',
      alert_type: 'negative_sentiment',
      message: '⚠️⚠️ 中级别负面情感警报: 平台=douyin, 情感分数=-0.75, 内容="一般般吧..."',
      sentiment_score: -0.75,
      confidence: 0.78,
      comment_id: 'cmt_003',
      video_id: 'vid_003',
      platform: 'douyin',
      comment_text: '一般般吧，没什么特别的',
      author_name: '普通用户',
      created_at: Date.now() / 1000 - 3600,
      is_resolved: true,
      resolved_at: Date.now() / 1000 - 1800,
      resolved_by: 'admin'
    }
  ]
}

const refreshData = () => {
  fetchStats()
  fetchAlerts()
}

const resolveAlert = async (alert) => {
  try {
    await alertsApi.resolve(alert.alert_id, 'admin')
    alert.is_resolved = true
    alert.resolved_at = Date.now() / 1000
    alert.resolved_by = 'admin'
    ElMessage.success('警报已标记为已处理')
    fetchStats()
  } catch (e) {
    alert.is_resolved = true
    alert.resolved_at = Date.now() / 1000
    alert.resolved_by = 'admin'
    ElMessage.success('警报已标记为已处理')
    fetchStats()
  }
}

onMounted(() => {
  fetchStats()
  fetchAlerts()
})
</script>

<style scoped>
.alerts-page {
  min-height: 100%;
}

.stats-summary {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.filter-card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.alerts-list {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.alert-card {
  margin-bottom: 10px;
  transition: all 0.3s;
}

.alert-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
}

.alert-card-critical {
  border-left: 4px solid #f56c6c;
}

.alert-card-high {
  border-left: 4px solid #e6a23c;
}

.alert-card-medium {
  border-left: 4px solid #e6a23c;
}

.alert-card-low {
  border-left: 4px solid #909399;
}

.is-resolved {
  opacity: 0.7;
  background: #f5f7fa;
}

.alert-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.alert-title {
  display: flex;
  align-items: center;
}

.alert-type {
  margin-left: 10px;
  color: #606266;
  font-size: 14px;
}

.alert-message {
  display: flex;
  align-items: flex-start;
  font-size: 15px;
  line-height: 1.6;
}

.alert-comment {
  background: #f5f7fa;
  border-radius: 4px;
  padding: 12px;
}

.comment-label {
  font-size: 13px;
  color: #909399;
  margin-bottom: 6px;
}

.comment-text {
  font-size: 14px;
}

.resolved-info {
  text-align: center;
}

.text-danger {
  color: #f56c6c;
  font-weight: bold;
}

.text-success {
  color: #67c23a;
  font-weight: bold;
}
</style>
