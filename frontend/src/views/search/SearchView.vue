<template>
  <div class="search-view">
    <div class="page-header">
      <h1 class="page-title">资源搜索</h1>
      <span class="page-subtitle">聚合搜索多网盘资源</span>
    </div>

    <div class="search-box">
      <el-input
        v-model="keyword"
        placeholder="输入关键词搜索，如：凡人修仙传、九门、2025最新电影"
        @keyup.enter="doSearch"
        :disabled="loading"
        clearable
      >
        <template #append>
          <el-button @click="doSearch" :loading="loading" type="primary">搜索</el-button>
        </template>
      </el-input>
    </div>

    <div v-if="searchHistory.length > 0 && !searched" class="history-box">
      <div class="history-header">
        <span class="history-title">搜索历史</span>
        <el-button text size="small" @click="clearHistory">清空</el-button>
      </div>
      <div class="history-tags">
        <el-tag
          v-for="h in searchHistory"
          :key="h"
          closable
          @close="removeHistory(h)"
          @click="keyword = h; doSearch()"
          class="history-tag"
        >{{ h }}</el-tag>
      </div>
    </div>

    <div v-if="loading" class="loading-box">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>正在搜索多个源，请稍候...</span>
    </div>

    <div v-if="!loading && results.length > 0" class="results-container">
      <div class="stats-bar">
        <span>共找到 {{ results.length }} 条结果{{ searchMode === 'all' ? '（全部来源）' : '（自建源）' }}</span>
        <div style="display: flex; gap: 8px;">
          <el-button v-if="searchMode === 'local'" size="small" type="warning" :loading="loadingMore" @click="searchMore">
            搜索更多来源
          </el-button>
          <el-select v-model="activeTab" placeholder="网盘分类" style="width: 150px">
            <el-option label="全部" value="all" />
            <el-option v-for="g in sortedGrouped" :key="g.type" :label="diskLabel(g.type)" :value="g.type" />
          </el-select>
        </div>
      </div>

      <div v-for="group in filteredGrouped" :key="group.type" class="disk-group">
        <div class="disk-header">
          <span class="disk-icon">{{ diskIcon(group.type) }}</span>
          <span class="disk-name">{{ diskLabel(group.type) }}</span>
          <el-tag size="small" type="info">{{ group.items.length }} 条</el-tag>
          <el-button v-if="group.type === 'baidu'" size="small" type="primary" @click="addAllBaidu(group.items)">
            全部添加到任务
          </el-button>
        </div>

        <div v-for="(item, idx) in group.items" :key="idx" class="result-item">
          <div class="result-title">{{ item.title || item.url }}</div>
          <div class="result-meta">
            <span class="result-url">{{ item.url }}</span>
            <span v-if="item.password" class="result-pwd">提取码: {{ item.password }}</span>
            <span class="result-source">{{ item.source }}</span>
            <span v-if="item.datetime" class="result-date">{{ item.datetime.substring(0, 10) }}</span>
          </div>
          <div class="result-actions">
            <el-button v-if="group.type === 'baidu'" size="small" type="primary" @click="addToTask(item)">
              添加到任务
            </el-button>
            <el-button size="small" @click="copyLink(item)">复制链接</el-button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="!loading && searched && results.length === 0" class="empty-box">
      <el-empty description="没有找到结果，试试其他关键词" />
    </div>
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: 'SearchView' })
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { httpClient } from '@/services/http'

const keyword = ref('')
const loading = ref(false)
const searched = ref(false)
const results = ref<any[]>([])
const grouped = ref<{type: string, items: any[]}[]>([])
const activeTab = ref('all')
const searchHistory = ref<string[]>(JSON.parse(localStorage.getItem('searchHistory') || '[]'))

const addHistory = (kw: string) => {
  const idx = searchHistory.value.indexOf(kw)
  if (idx >= 0) searchHistory.value.splice(idx, 1)
  searchHistory.value.unshift(kw)
  if (searchHistory.value.length > 20) searchHistory.value.pop()
  localStorage.setItem('searchHistory', JSON.stringify(searchHistory.value))
}

const removeHistory = (kw: string) => {
  searchHistory.value = searchHistory.value.filter(h => h !== kw)
  localStorage.setItem('searchHistory', JSON.stringify(searchHistory.value))
}

const clearHistory = () => {
  searchHistory.value = []
  localStorage.removeItem('searchHistory')
}
const searchMode = ref<'local' | 'all'>('local')
const loadingMore = ref(false)

const diskLabels: Record<string, string> = {
  baidu: '百度网盘', aliyun: '阿里云盘', quark: '夸克网盘', tianyi: '天翼云盘',
  uc: 'UC网盘', mobile: '移动云盘', '115': '115网盘', xunlei: '迅雷网盘',
  '123': '123网盘', pikpak: 'PikPak', magnet: '磁力链接', ed2k: '电驴链接',
  guangya: '光鸭云盘', others: '其他'
}
const diskIcons: Record<string, string> = {
  baidu: '🔵', aliyun: '🟡', quark: '🟢', tianyi: '☁️', uc: '🟠',
  mobile: '📱', '115': '💾', xunlei: '⚡', '123': '🔢', pikpak: '🎬',
  magnet: '🧲', ed2k: '🔗', guangya: '🦆', others: '📦'
}
const diskLabel = (k: string) => diskLabels[k] || k
const diskIcon = (k: string) => diskIcons[k] || '📦'

const sortedGrouped = computed(() => grouped.value)

const filteredGrouped = computed(() => {
  if (activeTab.value === 'all') return sortedGrouped.value
  return sortedGrouped.value.filter(g => g.type === activeTab.value)
})

const doSearch = async () => {
  if (!keyword.value.trim() || loading.value) return
  loading.value = true
  searched.value = true
  searchMode.value = 'local'
  addHistory(keyword.value.trim())
  try {
    const resp = await httpClient.post('/api/search', { keyword: keyword.value, sources: 'local' })
    if (resp.success) {
      results.value = resp.results || []
      grouped.value = resp.grouped || []
    }
  } catch (e) {
    ElMessage.error('搜索失败: ' + (e instanceof Error ? e.message : ''))
  } finally {
    loading.value = false
  }
}

const searchMore = async () => {
  if (!keyword.value.trim() || loadingMore.value) return
  loadingMore.value = true
  addHistory(keyword.value.trim())
  try {
    const resp = await httpClient.post('/api/search', { keyword: keyword.value, sources: 'all' })
    if (resp.success) {
      results.value = resp.results || []
      grouped.value = resp.grouped || []
      searchMode.value = 'all'
      ElMessage.success('已搜索全部来源，共 ' + resp.total + ' 条结果')
    }
  } catch (e) {
    ElMessage.error('搜索失败: ' + (e instanceof Error ? e.message : ''))
  } finally {
    loadingMore.value = false
  }
}

const addToTask = async (item: any) => {
  try {
    const resp = await httpClient.post('/api/task/add', {
      url: item.url,
      pwd: item.password || '',
      save_dir: '/我的资源',
      name: (item.title || '').substring(0, 50),
      schedule_mode: 'inherit',
      timeout_seconds: 3600
    })
    if (resp.success) {
      ElMessage.success('已添加到任务: ' + (item.title || item.url).substring(0, 30))
    } else {
      ElMessage.error('添加失败: ' + (resp.message || ''))
    }
  } catch (e) {
    ElMessage.error('添加失败: ' + (e instanceof Error ? e.message : ''))
  }
}

const addAllBaidu = (items: { url: string; password?: string; title?: string }[]) => {
  items.forEach((item, i) => {
    setTimeout(() => addToTask(item), i * 500)
  })
}

const copyLink = (item: any) => {
  // 根据网盘类型生成可直接打开的链接格式
  let text = item.url
  if (item.password) {
    if (item.url.includes('cloud.189.cn')) {
      // 天翼云: URL（访问码：xxx）
      text = item.url + '（访问码：' + item.password + '）'
    } else if (item.url.includes('pan.baidu.com')) {
      // 百度网盘: URL?pwd=xxx
      text = item.url + '?pwd=' + item.password
    } else {
      // 其他网盘: URL 提取码:xxx
      text = item.url + ' 提取码:' + item.password
    }
  }
  const ta = document.createElement('textarea')
  ta.value = text
  ta.style.position = 'fixed'
  ta.style.left = '-9999px'
  document.body.appendChild(ta)
  ta.select()
  try {
    document.execCommand('copy')
    ElMessage.success('已复制: ' + text)
  } catch (e) {
    ElMessage.warning('复制失败，请手动复制: ' + text)
  }
  document.body.removeChild(ta)
}
</script>

<style scoped>
.search-view { max-width: 900px; margin: 0 auto; padding: 0 20px; }
.page-header { display: flex; align-items: baseline; gap: 12px; padding: 16px 0; }
.page-title { font-size: 22px; font-weight: 600; margin: 0; }
.page-subtitle { color: #909399; font-size: 14px; }
.search-box { margin-bottom: 20px; }
.loading-box { text-align: center; padding: 40px; color: #909399; }
.loading-box .is-loading { font-size: 24px; margin-right: 8px; vertical-align: middle; }
.results-container { margin-top: 10px; }
.stats-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; padding: 8px 0; border-bottom: 1px solid #ebeef5; }
.disk-group { margin-bottom: 24px; }
.disk-header { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding-bottom: 8px; border-bottom: 2px solid #f0f0f0; }
.disk-icon { font-size: 20px; }
.disk-name { font-size: 16px; font-weight: 600; }
.result-item { padding: 12px; border: 1px solid #ebeef5; border-radius: 8px; margin-bottom: 8px; background: #fff; }
.result-item:hover { box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
.result-title { font-size: 14px; font-weight: 500; margin-bottom: 6px; word-break: break-all; }
.result-meta { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; color: #909399; margin-bottom: 8px; }
.result-url { color: #409eff; }
.result-pwd { color: #e6a23c; }
.result-source { background: #f0f2f5; padding: 1px 6px; border-radius: 4px; }
.result-date { color: #c0c4cc; }
.result-actions { display: flex; gap: 8px; }
.empty-box { padding: 40px 0; }
.history-box { margin-bottom: 16px; padding: 12px; background: #f8f9fa; border-radius: 8px; }
.history-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.history-title { font-size: 13px; color: #909399; }
.history-tags { display: flex; flex-wrap: wrap; gap: 8px; }
.history-tag { cursor: pointer; }
</style>
