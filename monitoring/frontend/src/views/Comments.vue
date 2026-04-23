<template>
  <div class="comments-page">
    <div class="filter-card">
      <el-form :inline="true" :model="filterForm" class="filter-form">
        <el-form-item label="情感标签">
          <el-select v-model="filterForm.sentiment_label" placeholder="全部" clearable style="width: 120px;">
            <el-option label="正面" value="positive" />
            <el-option label="中性" value="neutral" />
            <el-option label="负面" value="negative" />
          </el-select>
        </el-form-item>
        <el-form-item label="时间范围">
          <el-date-picker
            v-model="filterForm.timeRange"
            type="datetimerange"
            range-separator="至"
            start-placeholder="开始时间"
            end-placeholder="结束时间"
            format="YYYY-MM-DD HH:mm:ss"
            value-format="x"
            style="width: 350px;"
          />
        </el-form-item>
        <el-form-item label="平台">
          <el-select v-model="filterForm.platform" placeholder="全部" clearable style="width: 120px;">
            <el-option label="抖音" value="douyin" />
            <el-option label="快手" value="kuaishou" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchComments">
            <el-icon><Search /></el-icon>
            查询
          </el-button>
          <el-button @click="resetFilter">重置</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="table-card">
      <el-table
        :data="comments"
        v-loading="loading"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="sentiment_label" label="情感" width="100">
          <template #default="scope">
            <el-tag :type="getSentimentTagType(scope.row.sentiment_label)" effect="dark">
              {{ getSentimentLabel(scope.row.sentiment_label) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="sentiment_score" label="情感分数" width="120">
          <template #default="scope">
            <span :class="{
              'score-positive': scope.row.sentiment_score > 0,
              'score-negative': scope.row.sentiment_score < 0,
              'score-neutral': scope.row.sentiment_score === 0
            }">
              {{ scope.row.sentiment_score?.toFixed(2) || 0 }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="text" label="评论内容" min-width="250" show-overflow-tooltip />
        <el-table-column prop="author_name" label="评论者" width="120" />
        <el-table-column prop="platform" label="平台" width="100">
          <template #default="scope">
            <el-tag v-if="scope.row.platform === 'douyin'" type="danger">抖音</el-tag>
            <el-tag v-else-if="scope.row.platform === 'kuaishou'" type="primary">快手</el-tag>
            <span v-else>{{ scope.row.platform }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="like_count" label="点赞数" width="80" />
        <el-table-column prop="analyzed_at" label="分析时间" width="160">
          <template #default="scope">
            {{ formatTime(scope.row.analyzed_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="scope">
            <el-button type="primary" link @click="showDetail(scope.row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      
      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[20, 50, 100, 200]"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="handleSizeChange"
        @current-change="handleCurrentChange"
        style="margin-top: 20px; justify-content: flex-end;"
      />
    </div>

    <el-dialog
      v-model="detailVisible"
      title="评论详情"
      width="700px"
      :close-on-click-modal="false"
    >
      <el-descriptions :column="2" border v-if="currentComment">
        <el-descriptions-item label="情感标签">
          <el-tag :type="getSentimentTagType(currentComment.sentiment_label)" effect="dark">
            {{ getSentimentLabel(currentComment.sentiment_label) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="情感分数">
          {{ currentComment.sentiment_score?.toFixed(3) || 0 }}
        </el-descriptions-item>
        <el-descriptions-item label="置信度">
          {{ (currentComment.confidence * 100).toFixed(1) }}%
        </el-descriptions-item>
        <el-descriptions-item label="平台">
          <el-tag :type="currentComment.platform === 'douyin' ? 'danger' : 'primary'">
            {{ currentComment.platform === 'douyin' ? '抖音' : '快手' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="评论者">
          {{ currentComment.author_name || '未知' }}
        </el-descriptions-item>
        <el-descriptions-item label="视频ID">
          {{ currentComment.video_id || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="点赞数">
          {{ currentComment.like_count || 0 }}
        </el-descriptions-item>
        <el-descriptions-item label="回复数">
          {{ currentComment.reply_count || 0 }}
        </el-descriptions-item>
        <el-descriptions-item label="评论内容" :span="2">
          {{ currentComment.text }}
        </el-descriptions-item>
        <el-descriptions-item label="情感概率" :span="2">
          <el-tag type="success" style="margin-right: 10px;">
            正面: {{ (currentComment.probabilities?.positive * 100).toFixed(1) }}%
          </el-tag>
          <el-tag type="info" style="margin-right: 10px;">
            中性: {{ (currentComment.probabilities?.neutral * 100).toFixed(1) }}%
          </el-tag>
          <el-tag type="danger">
            负面: {{ (currentComment.probabilities?.negative * 100).toFixed(1) }}%
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="关键词" :span="2">
          <el-tag v-for="(keyword, index) in currentComment.keywords" :key="index" style="margin: 4px;">
            {{ keyword }}
          </el-tag>
        </el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { commentsApi } from '../api'
import dayjs from 'dayjs'

const loading = ref(false)
const allComments = ref([])
const total = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)
const isUsingMockData = ref(false)

const detailVisible = ref(false)
const currentComment = ref(null)

const filterForm = reactive({
  sentiment_label: '',
  platform: '',
  timeRange: null
})

const comments = computed(() => {
  if (isUsingMockData.value) {
    const start = (currentPage.value - 1) * pageSize.value
    const end = start + pageSize.value
    return allComments.value.slice(start, end)
  }
  return allComments.value
})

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

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  return dayjs(timestamp * 1000).format('YYYY-MM-DD HH:mm:ss')
}

const generateMockComments = (count = 100) => {
  const labels = ['positive', 'neutral', 'negative']
  const platforms = ['douyin', 'kuaishou']
  const texts = [
    '这个视频太精彩了，学到了很多！',
    '一般般吧，感觉没什么新意',
    '支持支持！up主继续加油',
    '不太喜欢这个风格，浪费时间',
    '哈哈哈，笑死我了',
    '背景音乐很好听',
    '这个观点我不同意',
    '看完收获很大，谢谢分享',
    '谁能给我解释一下？',
    '双击666，没毛病老铁',
    '这个产品真的很好用，推荐给大家',
    'up主讲得太对了，说到我心坎里',
    '我觉得一般般，没有想象中那么好',
    '这个观点我完全不认同，太片面了',
    '看完感觉很有收获，收藏了',
    'up主加油，期待更多好作品',
    '这个视频质量很高，画面音效都很好',
    '说实话，有点失望，内容太水了',
    '太好笑了，看了三遍还想笑',
    '背景音乐配得真好，很有感觉'
  ]
  const authors = ['小明', '小红', '张三', '李四', '王五', '赵六', '阿杰', '小美', '大龙', '二牛']
  
  const mockComments = []
  for (let i = 0; i < count; i++) {
    const label = labels[Math.floor(Math.random() * labels.length)]
    let score = 0
    if (label === 'positive') {
      score = Math.random() * 0.5 + 0.5
    } else if (label === 'negative') {
      score = -(Math.random() * 0.5 + 0.5)
    } else {
      score = (Math.random() - 0.5) * 0.3
    }
    
    mockComments.push({
      comment_id: `mock_${Date.now()}_${i}`,
      sentiment_label: label,
      sentiment_score: score,
      confidence: Math.random() * 0.3 + 0.7,
      text: texts[Math.floor(Math.random() * texts.length)],
      clean_text: texts[Math.floor(Math.random() * texts.length)],
      author_name: authors[Math.floor(Math.random() * authors.length)],
      platform: platforms[Math.floor(Math.random() * platforms.length)],
      like_count: Math.floor(Math.random() * 1000),
      reply_count: Math.floor(Math.random() * 100),
      analyzed_at: Date.now() / 1000 - Math.random() * 86400 * 3,
      probabilities: {
        positive: label === 'positive' ? 0.8 : 0.1,
        neutral: label === 'neutral' ? 0.8 : 0.1,
        negative: label === 'negative' ? 0.8 : 0.1
      },
      keywords: ['精彩', '支持', '分享', '有趣', '推荐'].slice(0, Math.floor(Math.random() * 3) + 1)
    })
  }
  
  return mockComments
}

const applyFilters = (data) => {
  let filtered = [...data]
  
  if (filterForm.sentiment_label) {
    filtered = filtered.filter(c => c.sentiment_label === filterForm.sentiment_label)
  }
  
  if (filterForm.platform) {
    filtered = filtered.filter(c => c.platform === filterForm.platform)
  }
  
  if (filterForm.timeRange && filterForm.timeRange.length === 2) {
    const start = filterForm.timeRange[0] / 1000
    const end = filterForm.timeRange[1] / 1000
    filtered = filtered.filter(c => c.analyzed_at >= start && c.analyzed_at <= end)
  }
  
  return filtered
}

const fetchComments = async () => {
  loading.value = true
  
  try {
    const params = {
      limit: pageSize.value,
      skip: (currentPage.value - 1) * pageSize.value
    }
    
    if (filterForm.sentiment_label) {
      params.sentiment_label = filterForm.sentiment_label
    }
    if (filterForm.platform) {
      params.platform = filterForm.platform
    }
    if (filterForm.timeRange && filterForm.timeRange.length === 2) {
      params.start_time = filterForm.timeRange[0] / 1000
      params.end_time = filterForm.timeRange[1] / 1000
    }
    
    const res = await commentsApi.list(params)
    allComments.value = res.data.comments || []
    total.value = res.data.comments?.length || 0
    isUsingMockData.value = false
  } catch (e) {
    console.log('获取评论失败，使用模拟数据')
    
    if (allComments.value.length === 0 || currentPage.value === 1) {
      allComments.value = generateMockComments(150)
    }
    
    const filtered = applyFilters(allComments.value)
    total.value = filtered.length
    
    allComments.value = filtered
    isUsingMockData.value = true
  } finally {
    loading.value = false
  }
}

const resetFilter = () => {
  filterForm.sentiment_label = ''
  filterForm.platform = ''
  filterForm.timeRange = null
  currentPage.value = 1
  
  allComments.value = generateMockComments(150)
  total.value = allComments.value.length
  isUsingMockData.value = true
}

const handleSizeChange = (size) => {
  pageSize.value = size
  currentPage.value = 1
}

const handleCurrentChange = (page) => {
  currentPage.value = page
}

const showDetail = (comment) => {
  currentComment.value = comment
  detailVisible.value = true
}

onMounted(() => {
  fetchComments()
})
</script>

<style scoped>
.comments-page {
  min-height: 100%;
}

.filter-card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.filter-form {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
}

.table-card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.05);
}

.score-positive {
  color: #67c23a;
  font-weight: bold;
}

.score-negative {
  color: #f56c6c;
  font-weight: bold;
}

.score-neutral {
  color: #909399;
}
</style>
