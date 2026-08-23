<template>
  <el-dialog
    v-model="visible"
    :title="editingTask ? '编辑任务' : '添加任务'"
    width="760px"
    :close-on-click-modal="false"
    class="add-task-dialog"
  >
    <el-form ref="formRef" :model="form" :rules="formRules" label-width="96px">
      <el-form-item label="任务名称" prop="name">
        <el-input v-model="form.name" placeholder="可选，用于标识任务" clearable />
      </el-form-item>

      <el-form-item label="转存链接" prop="url">
        <el-input
          v-model="form.url"
          placeholder="https://pan.baidu.com/s/xxx?pwd=1234"
          clearable
          @blur="handleShareUrlBlur"
          @paste="handlePaste"
        />
      </el-form-item>

      <el-form-item label="提取码">
        <el-input v-model="form.pwd" maxlength="16" placeholder="链接中有 pwd 时会自动提取" clearable />
      </el-form-item>

      <el-form-item label="文件选择">
        <div class="tree-browser">
          <div class="browser-toolbar">
            <span>分享文件浏览器（不勾选表示全部保存）</span>
            <el-button size="small" :loading="shareTreeLoading" @click="loadShareTree">加载/刷新</el-button>
          </div>
          <el-tree
            ref="shareTreeRef"
            node-key="path"
            show-checkbox
            default-expand-all
            :data="shareTree"
            :props="{ label: 'name', children: 'children' }"
            :empty-text="form.url ? '点击“加载/刷新”读取文件列表' : '请先输入分享链接'"
            @check="syncSelectedItems"
          />
        </div>
      </el-form-item>

      <el-form-item label="保存路径" prop="save_dir">
        <div class="input-with-button">
          <el-input v-model="form.save_dir" placeholder="例如：/我的资源/电影" clearable />
          <el-button @click="openPanBrowser">浏览</el-button>
        </div>
      </el-form-item>

      <el-form-item label="保存名称" prop="save_name">
        <el-input v-model="form.save_name" placeholder="可选；将在保存路径下创建此子目录" clearable />
        <div class="form-help">最终保存位置：{{ finalSavePath }}</div>
      </el-form-item>

      <el-form-item label="目录结构">
        <el-radio-group v-model="form.save_mode">
          <el-radio value="preserve">保留原目录结构</el-radio>
          <el-radio value="flatten">扁平化保存</el-radio>
        </el-radio-group>
      </el-form-item>

      <el-form-item label="定时方式">
        <el-radio-group v-model="form.schedule_mode" @change="handleScheduleModeChange">
          <el-radio value="inherit">使用全局定时</el-radio>
          <el-radio value="custom">简单定时</el-radio>
          <el-radio value="disabled">不启用</el-radio>
        </el-radio-group>
      </el-form-item>

      <el-form-item v-if="form.schedule_mode === 'custom'" label="时间段">
        <div class="schedule-list">
          <div v-for="(rule, index) in form.schedule_rules" :key="rule.rule_uid" class="schedule-rule">
            <el-checkbox-group v-model="rule.weekdays" class="weekday-group">
              <el-checkbox v-for="day in weekdayOptions" :key="day.value" :value="day.value">
                {{ day.label }}
              </el-checkbox>
            </el-checkbox-group>
            <div class="schedule-time-row">
              <el-time-picker v-model="rule.time" value-format="HH:mm" format="HH:mm" placeholder="选择时间" />
              <el-button v-if="form.schedule_rules.length > 1" type="danger" plain @click="removeScheduleRule(index)">删除</el-button>
            </div>
          </div>
          <el-button plain @click="addScheduleRule">添加时间段</el-button>
          <el-button type="warning" plain @click="selectAllWeekdays" style="margin-left: 8px">一键全选周一到周日</el-button>
          <div class="form-help">自动生成 Cron：{{ cronPreview || '请完整选择星期和时间' }}</div>
        </div>
      </el-form-item>

      <el-form-item label="超时（秒）">
        <el-input-number v-model="form.timeout_seconds" :min="30" :max="86400" :step="30" />
      </el-form-item>

      <el-form-item label="分类" prop="category">
        <el-autocomplete
          v-model="form.category"
          :fetch-suggestions="searchCategories"
          placeholder="可选，用于任务分类"
          clearable
          value-key="value"
          style="width: 100%"
        />
      </el-form-item>

      <el-form-item label="文件过滤" prop="regex_pattern">
        <el-autocomplete
          v-model="form.regex_pattern"
          :fetch-suggestions="searchRegexPatterns"
          placeholder="如：(\\d+)[-_]4[kK]\\.mp4$ 用于匹配需要转存的文件"
          clearable
          value-key="value"
          style="width: 100%"
        />
        <div class="form-help">正则表达式，用于匹配需要转存的文件，留空表示不过滤</div>
      </el-form-item>

      <el-form-item label="文件重命名" prop="regex_replace">
        <el-autocomplete
          v-model="form.regex_replace"
          :fetch-suggestions="searchRegexReplaces"
          placeholder="如：第\\1集.mp4 用于重命名文件"
          clearable
          value-key="value"
          style="width: 100%"
        />
        <div class="form-help">正则表达式替换，用于重命名文件，留空表示不重命名</div>
      </el-form-item>
      <el-form-item label="时间筛选">
        <el-date-picker
          v-model="form.min_file_date"
          type="date"
          value-format="YYYY-MM-DD"
          placeholder="可选，早于此日期的文件将被跳过"
          clearable
          style="width: 100%"
        />
        <div class="form-help">设置日期后，只转存此日期之后分享的文件</div>
      </el-form-item>

      <el-form-item label="大小筛选">
        <el-input v-model="form.min_file_size" placeholder="可选，如：100MB" clearable />
        <div class="form-help">低于此大小的文件不会被转存，支持 B/KB/MB/GB/TB</div>
      </el-form-item>

      <el-form-item label="自动更新时间">
        <el-switch v-model="form.auto_update_date" />
        <div class="form-help">开启后，转存到最新集数时自动更新时间筛选为当前时间</div>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleCancel">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="handleSubmit">
        {{ editingTask ? '更新' : '添加' }}
      </el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="panBrowserVisible" title="选择百度网盘目录" width="620px" append-to-body>
    <el-breadcrumb separator="/" class="breadcrumbs">
      <el-breadcrumb-item><a @click.prevent="loadPanPath('/')">根目录</a></el-breadcrumb-item>
      <el-breadcrumb-item v-for="crumb in panBreadcrumbs" :key="crumb.path">
        <a @click.prevent="loadPanPath(crumb.path)">{{ crumb.name }}</a>
      </el-breadcrumb-item>
    </el-breadcrumb>
    <div v-loading="panLoading" class="pan-directory-list">
      <el-empty v-if="!panLoading && panDirectories.length === 0" description="当前目录没有子目录" />
      <button v-for="directory in panDirectories" :key="directory.path" class="directory-row" @click="loadPanPath(directory.path)">
        📁 {{ directory.name }}
      </button>
    </div>
    <template #footer>
      <span class="selected-path">当前：{{ panPath }}</span>
      <el-button @click="panBrowserVisible = false">取消</el-button>
      <el-button type="primary" @click="selectPanPath">选择当前目录</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance } from 'element-plus'
import { storeToRefs } from 'pinia'
import { useTaskStore } from '@/stores/tasks'
import { apiService } from '@/services'
import type { PanDirectory, ScheduleRule, SelectedItem, ShareTreeNode, Task } from '@/types'

interface Props {
  modelValue: boolean
  task?: Task | null
}

interface Emits {
  (event: 'update:modelValue', value: boolean): void
  (event: 'success'): void
}

const props = withDefaults(defineProps<Props>(), { task: null })
const emit = defineEmits<Emits>()
const taskStore = useTaskStore()
const { taskCategories, taskRegexPatterns, taskRegexReplaces, getDefaultSavePath } = storeToRefs(taskStore)

const visible = computed({
  get: () => props.modelValue,
  set: value => emit('update:modelValue', value)
})
const editingTask = computed(() => props.task)

const formRef = ref<FormInstance>()
const shareTreeRef = ref<any>()
const submitting = ref(false)
const shareTreeLoading = ref(false)
const shareTree = ref<ShareTreeNode[]>([])
const panBrowserVisible = ref(false)
const panLoading = ref(false)
const panPath = ref('/')
const panDirectories = ref<PanDirectory[]>([])

const browserTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'
const weekdayOptions = [
  { value: 1, label: '周一' }, { value: 2, label: '周二' },
  { value: 3, label: '周三' }, { value: 4, label: '周四' },
  { value: 5, label: '周五' }, { value: 6, label: '周六' },
  { value: 7, label: '周日' }
]

const newRule = (): ScheduleRule => ({
  rule_uid: globalThis.crypto?.randomUUID?.().replace(/-/g, '').slice(0, 16) || `${Date.now()}${Math.random()}`.replace('.', '').slice(0, 16),
  weekdays: [],
  time: '09:00',
  timezone: browserTimezone
})

const form = reactive({
  name: '',
  url: '',
  pwd: '',
  save_dir: '',
  save_name: '',
  save_mode: 'preserve' as 'preserve' | 'flatten',
  selection_mode: 'all' as 'all' | 'selected',
  selected_items: [] as SelectedItem[],
  schedule_mode: 'inherit' as 'inherit' | 'custom' | 'disabled',
  schedule_rules: [] as ScheduleRule[],
  timeout_seconds: 1800,
  category: '',
  regex_pattern: '',
  regex_replace: '',
  min_file_date: '',
  min_file_size: '',
  auto_update_date: false
})

const formRules = {
  url: [
    { required: true, message: '请输入分享链接', trigger: 'blur' },
    {
      validator: (_rule: unknown, value: string, callback: (error?: Error) => void) => {
        try {
          const parsed = new URL(value)
          callback(parsed.protocol === 'https:' && parsed.hostname === 'pan.baidu.com' ? undefined : new Error('请输入有效的百度网盘 HTTPS 链接'))
        } catch {
          callback(new Error('请输入有效的百度网盘链接'))
        }
      },
      trigger: 'blur'
    }
  ],
  save_dir: [{ required: true, message: '请选择或输入保存路径', trigger: 'blur' }],
  save_name: [{ pattern: /^[^\\/:*?"<>|.][^\\/:*?"<>|]*$|^$/, message: '保存名称不能包含路径符号或以点开头', trigger: 'blur' }]
}

const finalSavePath = computed(() => {
  const base = (`/${form.save_dir || ''}`).replace(/\/+/g, '/').replace(/\/$/, '') || '/'
  if (!form.save_name) return base
  const lastSegment = base.split('/').filter(Boolean).at(-1)
  return lastSegment === form.save_name ? base : `${base === '/' ? '' : base}/${form.save_name}`
})

const cronPreview = computed(() => form.schedule_rules
  .filter(rule => rule.time && rule.weekdays.length)
  .map(rule => {
    const [hour, minute] = rule.time.split(':')
    const days = rule.weekdays.map(day => day === 7 ? 0 : day).sort((a, b) => a - b).join(',')
    return `${minute} ${hour} * * ${days}`
  })
  .join('；'))

const panBreadcrumbs = computed(() => {
  const parts = panPath.value.split('/').filter(Boolean)
  return parts.map((name, index) => ({ name, path: `/${parts.slice(0, index + 1).join('/')}` }))
})

// ?????????????????????
// ????:
// - ????: https://pan.baidu.com/s/xxx?pwd=1234
// - ???: https://pan.baidu.com/s/1xxx
// - ????: "??????????????xxx?, ???@@xxxx&????"
// - ??: @@xxxx&
// - ???? pan.baidu.com ?????
// ?????????????????????
// ????:
// - ????: https://pan.baidu.com/s/xxx?pwd=1234
// - ???: https://pan.baidu.com/s/1xxx
// - ????: "??????????????xxx?, ???@@xxxx&"
// - ????1: ???@@??????????%
// - ????2: ???@@??????????&
// - ????3: ????????????
// Auto-extract Baidu Pan link and password from pasted text.
// Supported formats:
// - Full URL: https://pan.baidu.com/s/xxx?pwd=1234
// - Short URL: https://pan.baidu.com/s/1xxx
// - Share text: "I shared file \"xxx\" via Baidu Pan, 口令：@@xxxx&"
// - 口令 format 1: 口令：@@再现须密长方微真喀戈%
// - 口令 format 2: 口令：@@软何贮乏丨丢差贵么剫&
// - 口令 format 3: 口令： directly followed by chars
// Auto-extract Baidu Pan link and password from pasted text.
// Supported formats:
// - Full URL: https://pan.baidu.com/s/xxx?pwd=1234
// - Short URL: https://pan.baidu.com/s/1xxx
// - Share text with kouling
// Auto-extract Baidu Pan link and password from pasted text.
// Supported formats:
// - Full URL: https://pan.baidu.com/s/xxx?pwd=1234
// - Share text: "link + kouling"
// - Kouling only: kouling + @@xxx& or !!xxx%
const extractPanLink = (text: string): { url: string; pwd: string } => {
  let url = ''
  let pwd = ''

  // 1. Extract Baidu Pan share URL
  const urlMatch = text.match(/https?:\/\/pan\.baidu\.com\/s\/(?:init\?surl=)?([a-zA-Z0-9_-]+)/)
  if (urlMatch) {
    url = urlMatch[0].includes('surl=') 
      ? `https://pan.baidu.com/s/${urlMatch[1]}`
      : urlMatch[0].split('?')[0].split('#')[0]
  }

  // 2. Extract pwd from URL parameter
  const pwdParamMatch = text.match(/[?&]pwd=([a-zA-Z0-9]+)/)
  if (pwdParamMatch) {
    pwd = pwdParamMatch[1]
  }

  // 3. Extract kouling from various formats
  if (!pwd) {
    // Format 1: kouling\uff1a@@xxx&  or  kouling\uff1a!!xxx%
    // Match after "kouling" with any prefix chars (@@, !! etc.)
    const koulingMatch = text.match(/\u53e3\u4ee4[\s:\uff1a]*([@!]+[^\s\uff0c\u3002\uff01\uff1f,.;\u3001&%]+)[&%]?/)
    if (koulingMatch) {
      let raw = koulingMatch[1].trim()
      // Remove leading @@, !!, etc.
      raw = raw.replace(/^[@!]+/, '')
      if (raw) pwd = raw
    }
  }

  // 4. Try @@xxx& or @@xxx% or !!xxx% format anywhere in text
  if (!pwd) {
    const codeMatch = text.match(/@@([^&%\s]+)[&%]?/)
    if (codeMatch) {
      pwd = codeMatch[1].replace(/[&%]$/, '')
    } else {
      const exclMatch = text.match(/!!([^&%\s]+)[&%]?/)
      if (exclMatch) {
        pwd = exclMatch[1].replace(/[&%]$/, '')
      }
    }
  }

  // 5. Try to extract surl from text if no full URL found
  if (!url) {
    const surlMatch = text.match(/s\/([a-zA-Z0-9_-]{6,})/)
    if (surlMatch) {
      url = `https://pan.baidu.com/s/${surlMatch[1]}`
    }
  }

  return { url, pwd }
}

const splitShareUrl = () => {
  const raw = form.url.trim().split('#')[0]
  try {
    const parsed = new URL(raw)
    const linkPwd = parsed.searchParams.get('pwd') || ''
    if (linkPwd) form.pwd = linkPwd
    parsed.searchParams.delete('pwd')
    form.url = parsed.toString().replace(/\?$/, '')
  } catch {
    // 表单校验会给出用户可读的错误。
  }
  return { url: form.url, pwd: form.pwd.trim() }
}

// ???????????????????????????
// 常用视频格式预设过滤规则

const searchRegexPatterns = (queryString: string, callback: (suggestions: any[]) => void) => {
  const commonPatterns = [
    '^(\\d+)\\.mp4$',           // \u6570\u5b57\u547d\u540d\u7684mp4\u6587\u4ef6
    '^.*\\.(mp4|mkv|avi)$',     // \u89c6\u9891\u6587\u4ef6
    '^.*\\.(jpg|png|gif)$',     // \u56fe\u7247\u6587\u4ef6
    '^.*\\.pdf$'                // PDF\u6587\u4ef6
  ]
  const allPatterns = [...new Set([...commonPatterns, ...taskRegexPatterns.value])]
  const suggestions = allPatterns
    .filter(pattern => pattern.toLowerCase().includes(queryString.toLowerCase()))
    .map(pattern => ({ value: pattern }))
  callback(suggestions)
}

const searchRegexReplaces = (queryString: string, callback: (suggestions: any[]) => void) => {
  const commonReplaces = [
    '\u7b2c$1\u96c6.mp4',               // \u7b2cX\u96c6\u683c\u5f0f
    'S01E$1.mp4',              // \u7f8e\u5267\u683c\u5f0f
    '$1\u8bdd.mp4'                 // \u52a8\u6f2b\u683c\u5f0f
  ]
  const allReplaces = [...new Set([...commonReplaces, ...taskRegexReplaces.value])]
  const suggestions = allReplaces
    .filter(replace => replace.toLowerCase().includes(queryString.toLowerCase()))
    .map(replace => ({ value: replace }))
  callback(suggestions)
}
const searchCategories = (query: string, cb: (results: {value: string}[]) => void) => {
  const cats = taskCategories.value.filter((c: string) => !query || c.includes(query))
  cb(cats.map((c: string) => ({ value: c })))
}

const handlePaste = () => {
  // 粘贴后等一下让 v-model 更新，再自动提取链接和口令
  setTimeout(() => handleShareUrlBlur(), 50)
}

const handleShareUrlBlur = async () => {
  if (!form.url) return
  // Try to resolve kouling via backend API
  if (!form.url.startsWith('http://') && !form.url.startsWith('https://')) {
    try {
      const resp = await apiService.resolveKouling(form.url)
      if (resp.success && resp.url) {
        form.url = resp.url
        if (resp.pwd) form.pwd = resp.pwd
      }
    } catch (e) {
      console.error('resolve kouling failed:', e)
    }
  }
  // Always try to extract link and kouling from the input text
  const extracted = extractPanLink(form.url)
  if (extracted.url) {
    form.url = extracted.url
  }
  if (extracted.pwd && !form.pwd) {
    form.pwd = extracted.pwd
  }
  const { url, pwd } = splitShareUrl()
  try {
    const response = await apiService.getShareInfo(url, pwd)
    if (response.success && response.folder_name) {
      if (!form.name) form.name = response.folder_name
      if (!form.save_name) form.save_name = response.folder_name
    }
  } catch {
    // 文件树接口会显示更完整的链接或提取码错误。
  }
  await loadShareTree()
}

const loadShareTree = async () => {
  if (!form.url || shareTreeLoading.value) return
  const { url, pwd } = splitShareUrl()
  shareTreeLoading.value = true
  try {
    const response = await apiService.getShareTree(url, pwd)
    if (!response.success) throw new Error(response.message || '读取分享文件失败')
    shareTree.value = response.tree || response.data?.tree || []
    await nextTick()
    shareTreeRef.value?.setCheckedKeys(form.selected_items.map(item => item.path))
  } catch (error) {
    shareTree.value = []
    ElMessage.error(`读取分享文件失败：${error instanceof Error ? error.message : error}`)
  } finally {
    shareTreeLoading.value = false
  }
}

const syncSelectedItems = () => {
  // 编辑任务时如果分享接口暂时读取失败，保留原有选择，不能误改成“全部”。
  if (!shareTree.value.length) return
  const checked = (shareTreeRef.value?.getCheckedNodes(false, false) || []) as ShareTreeNode[]
  const checkedByPath = new Map(checked.map(node => [node.path, node]))
  const minimalChecked = checked.filter(node => {
    const segments = node.path.split('/')
    for (let index = 1; index < segments.length; index += 1) {
      const parent = checkedByPath.get(segments.slice(0, index).join('/'))
      if (parent?.kind === 'dir') return false
    }
    return true
  })
  form.selected_items = minimalChecked.map(node => ({ path: node.path, kind: node.kind }))
  form.selection_mode = form.selected_items.length ? 'selected' : 'all'
}

const loadPanPath = async (path: string) => {
  panLoading.value = true
  try {
    const response = await apiService.getPanDirectories(path)
    if (!response.success) throw new Error(response.message || '读取网盘目录失败')
    panPath.value = response.path || path
    panDirectories.value = response.directories || response.data?.directories || []
  } catch (error) {
    ElMessage.error(`读取网盘目录失败：${error instanceof Error ? error.message : error}`)
  } finally {
    panLoading.value = false
  }
}

const openPanBrowser = async () => {
  panBrowserVisible.value = true
  await loadPanPath(form.save_dir || '/')
}

const selectPanPath = () => {
  form.save_dir = panPath.value
  panBrowserVisible.value = false
}

const selectAllWeekdays = () => {
  if (form.schedule_rules.length > 0) {
    form.schedule_rules[0].weekdays = [1, 2, 3, 4, 5, 6, 7]
  }
}

const addScheduleRule = () => form.schedule_rules.push(newRule())
const removeScheduleRule = (index: number) => form.schedule_rules.splice(index, 1)
const handleScheduleModeChange = () => {
  if (form.schedule_mode === 'custom' && !form.schedule_rules.length) addScheduleRule()
  if (form.schedule_mode !== 'custom') form.schedule_rules = []
}

const resetForm = () => {
  Object.assign(form, {
    name: '', url: '', pwd: '', save_dir: getDefaultSavePath.value || '/', save_name: '',
    save_mode: 'preserve', selection_mode: 'all', selected_items: [],
    schedule_mode: 'inherit', schedule_rules: [], timeout_seconds: 1800,
    category: '', regex_pattern: '', regex_replace: ''
  })
  shareTree.value = []
  formRef.value?.clearValidate()
}

const loadTaskData = (task: Task) => {
  // Use direct property assignment instead of Object.assign to ensure
  // Vue 3 reactive proxy setters are triggered correctly for every field.
  form.name = task.name || ''
  form.url = task.url
  form.pwd = task.pwd || ''
  form.save_dir = task.save_dir
  form.save_name = task.save_name || ''
  form.save_mode = task.save_mode || 'preserve'
  form.selection_mode = task.selection_mode || 'all'
  form.selected_items = task.selected_items ? [...task.selected_items] : []
  form.schedule_mode = task.schedule_mode || 'inherit'
  form.schedule_rules = task.schedule_rules ? structuredClone(task.schedule_rules) : []
  form.timeout_seconds = task.timeout_seconds || 1800
  form.category = task.category || ''
  form.regex_pattern = task.regex_pattern || ''
  form.regex_replace = task.regex_replace || ''
  form.min_file_date = task.min_file_date || ''
  form.min_file_size = task.min_file_size || ''
  form.auto_update_date = task.auto_update_date || false
}

const handleSubmit = async () => {
  if (!formRef.value || !(await formRef.value.validate().catch(() => false))) return
  syncSelectedItems()
  if (form.schedule_mode === 'custom' && form.schedule_rules.some(rule => !rule.time || !rule.weekdays.length)) {
    ElMessage.warning('每个时间段都必须选择至少一个星期和一个时间')
    return
  }
  submitting.value = true
  try {
    const payload = {
      ...form,
      schedule_rules: form.schedule_mode === 'custom' ? form.schedule_rules : [],
      selection_mode: form.selected_items.length ? 'selected' as const : 'all' as const
    }
    if (editingTask.value) await taskStore.updateTask(editingTask.value.task_uid, payload)
    else await taskStore.addTask(payload)
    ElMessage.success(editingTask.value ? '任务已更新' : '任务已添加')
    visible.value = false
    emit('success')
  } catch (error) {
    ElMessage.error(`操作失败：${error instanceof Error ? error.message : error}`)
  } finally {
    submitting.value = false
  }
}

const handleCancel = () => { visible.value = false }

// only in visible change trigger backfill
// add immediate:true because :key change causes component destroy-recreate,
// new component mount time visible already true, without immediate will not trigger
watch(visible, async (isVisible) => {
  if (!isVisible) return
  // edit: fetch fresh task data from API to backfill (more reliable than props),
  // avoiding Object.assign on reactive form failing to set fields
  if (props.task && props.task.task_uid) {
    let loaded = false
    try {
      const response = await apiService.getTaskStatus(props.task.task_uid)
      if (response.success) {
        const taskData = response.status || response.data
        if (taskData) {
          loadTaskData(taskData)
          loaded = true
        }
      }
    } catch (e) {
      console.error('fetch task data failed, fallback to props.task:', e)
    }
    if (!loaded) loadTaskData(props.task)
  } else {
    resetForm()
  }
  await nextTick()
  if (form.url) await loadShareTree()
}, { immediate: true })
</script>

<style scoped>
.tree-browser { width: 100%; min-height: 150px; max-height: 300px; overflow: auto; padding: 10px; border: 1px solid var(--el-border-color); border-radius: 6px; }
.browser-toolbar, .schedule-time-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; }
.input-with-button { display: flex; width: 100%; gap: 8px; }
.form-help { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; margin-top: 4px; }
.schedule-list { width: 100%; }
.schedule-rule { padding: 10px; margin-bottom: 10px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.weekday-group { display: flex; flex-wrap: wrap; }
.breadcrumbs { margin-bottom: 14px; }
.pan-directory-list { min-height: 220px; max-height: 420px; overflow: auto; }
.directory-row { display: block; width: 100%; padding: 10px; border: 0; border-bottom: 1px solid var(--el-border-color-lighter); background: transparent; text-align: left; cursor: pointer; }
.directory-row:hover { background: var(--el-fill-color-light); }
.selected-path { float: left; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 768px) {
  :deep(.add-task-dialog) { width: 96% !important; margin-top: 2vh; }
  :deep(.el-form-item__label) { width: 82px !important; }
  :deep(.el-form-item__content) { margin-left: 82px !important; }
}
</style>
