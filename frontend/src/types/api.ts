// API 相关类型定义

export interface ApiResponse<T = any> {
  success: boolean
  message?: string
  data?: T
  [key: string]: any
}

// 任务相关类型
export interface Task {
  order: number
  task_uid: string
  name?: string
  url: string
  save_dir: string
  pwd?: string
  status: 'idle' | 'running' | 'success' | 'skipped' | 'partial' | 'failed' | 'timed_out' | 'cancelled'
  message?: string
  category?: string
  cron?: string
  regex_pattern?: string
  regex_replace?: string
  share_info?: ShareInfo
  created_at?: string
  updated_at?: string
  last_execute_time?: number
  transferred_files?: string[]
  save_name?: string
  save_mode?: 'preserve' | 'flatten'
  selection_mode?: 'all' | 'selected'
  selected_items?: SelectedItem[]
  schedule_mode?: 'inherit' | 'custom' | 'disabled'
  schedule_rules?: ScheduleRule[]
  timeout_seconds?: number
  min_file_date?: string
  min_file_size?: string
  auto_update_date?: boolean
  progress?: TaskProgress
}

export interface SelectedItem {
  path: string
  kind: 'file' | 'dir'
}

export interface ScheduleRule {
  rule_uid?: string
  weekdays: number[]
  time: string
  timezone: string
}

export interface TaskProgress {
  step: number
  total_steps: number
  code: string
  percent: number
}

export interface ShareTreeNode extends SelectedItem {
  name: string
  size: number
  children: ShareTreeNode[]
}

export interface PanDirectory {
  name: string
  path: string
  kind: 'dir'
}

export interface ShareInfo {
  url: string
  password?: string
  expires_at?: string
}

export interface CreateTaskRequest {
  url: string
  save_dir: string
  pwd?: string
  name?: string
  category?: string
  cron?: string
  regex_pattern?: string
  regex_replace?: string
  save_name?: string
  save_mode?: 'preserve' | 'flatten'
  selection_mode?: 'all' | 'selected'
  selected_items?: SelectedItem[]
  schedule_mode?: 'inherit' | 'custom' | 'disabled'
  schedule_rules?: ScheduleRule[]
  timeout_seconds?: number
  min_file_date?: string
  min_file_size?: string
  auto_update_date?: boolean
}

export interface UpdateTaskRequest {
  url?: string
  save_dir?: string
  pwd?: string
  name?: string
  category?: string
  cron?: string
  regex_pattern?: string
  regex_replace?: string
  save_name?: string
  save_mode?: 'preserve' | 'flatten'
  selection_mode?: 'all' | 'selected'
  selected_items?: SelectedItem[]
  schedule_mode?: 'inherit' | 'custom' | 'disabled'
  schedule_rules?: ScheduleRule[]
  timeout_seconds?: number
  min_file_date?: string
  min_file_size?: string
  auto_update_date?: boolean
}

export interface TaskOperation {
  type: 'execute' | 'edit' | 'delete' | 'share'
  taskId: string
}

export interface BatchOperation {
  type: 'execute' | 'delete'
  taskIds: string[]
}

// 用户相关类型
export interface User {
  username: string
  is_current: boolean
  quota?: UserQuota
  cookies_valid?: boolean
  last_active?: string
}

export interface UserQuota {
  used: number
  total: number
  used_formatted: string
  total_formatted: string
  percent: number
}

export interface CreateUserRequest {
  username: string
  cookies: string
}

export interface UpdateUserRequest {
  original_username: string
  username: string
  cookies: string
}

// 配置相关类型
export interface Config {
  notifications: NotificationConfig
  scheduling: SchedulingConfig
  sharing: SharingConfig
  general: GeneralConfig
}

export interface NotificationConfig {
  enabled: boolean
  webhook_url?: string
  custom_fields?: Record<string, string>
}

export interface SchedulingConfig {
  enabled: boolean
  interval: number
  start_time?: string
  end_time?: string
}

export interface SharingConfig {
  enabled: boolean
  default_password: boolean
  default_period: number
}

export interface GeneralConfig {
  max_retries: number
  timeout: number
  concurrent_limit: number
}

// 日志相关类型
export interface LogEntry {
  timestamp: string
  level: 'INFO' | 'WARNING' | 'ERROR' | 'DEBUG'
  message: string
  module?: string
}

// 版本相关类型
export interface VersionInfo {
  current: string
  latest: string
  has_update: boolean
  update_url?: string
  release_notes?: string
}
