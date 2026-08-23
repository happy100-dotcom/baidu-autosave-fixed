// 任务管理状态
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { apiService } from '@/services'
import type { Task, CreateTaskRequest, UpdateTaskRequest } from '@/types'
import { TASK_STATUS } from '@/utils/constants'
import { getErrorMessage } from '@/utils/helpers'

export const useTaskStore = defineStore('tasks', () => {
  // 状态
  const tasks = ref<Task[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const selectedTaskIds = ref<Set<string>>(new Set())

  // 计算属性
  const tasksByStatus = computed(() => {
    const groups = {
      idle: [] as Task[],
      failed: [] as Task[],
      running: [] as Task[],
      success: [] as Task[],
      skipped: [] as Task[],
      partial: [] as Task[],
      timed_out: [] as Task[],
      cancelled: [] as Task[]
    }
    
    tasks.value.forEach(task => {
      const status = task.status as keyof typeof groups
      if (groups[status]) {
        groups[status].push(task)
      }
    })
    
    return groups
  })

  const taskCategories = computed(() => {
    const categories = new Set<string>()
    tasks.value.forEach(task => {
      if (task.category) {
        categories.add(task.category)
      }
    })
    return Array.from(categories)
  })

  const taskSavePaths = computed(() => {
    const paths = new Set<string>()
    tasks.value.forEach(task => {
      if (task.save_dir) {
        paths.add(task.save_dir)
      }
    })
    return Array.from(paths)
  })

  const taskCronRules = computed(() => {
    const crons = new Set<string>()
    tasks.value.forEach(task => {
      if (task.cron) {
        crons.add(task.cron)
      }
    })
    return Array.from(crons)
  })

  const taskRegexPatterns = computed(() => {
    const patterns = new Set<string>()
    tasks.value.forEach(task => {
      if (task.regex_pattern) {
        patterns.add(task.regex_pattern)
      }
    })
    return Array.from(patterns)
  })

  const taskRegexReplaces = computed(() => {
    const replaces = new Set<string>()
    tasks.value.forEach(task => {
      if (task.regex_replace) {
        replaces.add(task.regex_replace)
      }
    })
    return Array.from(replaces)
  })

  // 获取最新任务的保存路径的父目录作为默认路径
  const getDefaultSavePath = computed(() => {
    if (tasks.value.length === 0) return ''
    
    // 找到order最大的任务（最新任务）
    const latestTask = tasks.value.reduce((latest, current) => {
      return (current.order > latest.order) ? current : latest
    })
    
    if (!latestTask.save_dir) return ''
    
    // 获取路径的父目录
    const pathParts = latestTask.save_dir.split('/').filter(part => part.length > 0)
    pathParts.pop() // 移除最后一部分（文件/文件夹名）
    const basePath = pathParts.join('/')
    return basePath ? `/${basePath}` : ''
  })

  const taskStats = computed(() => {
    const stats = {
      total: tasks.value.length,
      idle: 0,
      failed: 0,
      running: 0,
      success: 0,
      skipped: 0,
      partial: 0,
      timed_out: 0,
      cancelled: 0
    }

    tasks.value.forEach(task => {
      const status = task.status as keyof typeof stats
      if (stats.hasOwnProperty(status)) {
        stats[status]++
      }
    })

    return stats
  })

  const selectedTasks = computed(() => {
    return tasks.value.filter(task => selectedTaskIds.value.has(task.task_uid))
  })

  // 操作方法
  const fetchTasks = async () => {
    loading.value = true
    error.value = null
    
    try {
      const response = await apiService.getTasks()
      if (response.success) {
        const taskList = response.tasks || response.data?.tasks || []
        tasks.value = taskList.sort((a: Task, b: Task) => (a.order || 0) - (b.order || 0))
      } else {
        throw new Error(response.message || '获取任务列表失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      console.error('获取任务列表失败:', err)
    } finally {
      loading.value = false
    }
  }

  const addTask = async (taskData: CreateTaskRequest) => {
    try {
      const response = await apiService.createTask(taskData)
      if (response.success) {
        await fetchTasks() // 重新获取任务列表
        return true
      } else {
        throw new Error(response.message || '添加任务失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const updateTask = async (taskId: string, taskData: UpdateTaskRequest) => {
    try {
      const response = await apiService.updateTask(taskId, taskData)
      if (response.success) {
        // 直接用后端返回的完整任务数据更新本地 store，不依赖 fetchTasks 网络请求。
        // 这样即使后续 fetchTasks 因网络波动失败，编辑弹窗下次打开时也能显示最新数据。
        const updatedTask = response.task as Task | undefined
        if (updatedTask && updatedTask.task_uid) {
          const idx = tasks.value.findIndex(t => t.task_uid === updatedTask.task_uid)
          if (idx !== -1) {
            tasks.value[idx] = updatedTask
          } else {
            await fetchTasks()
          }
        } else {
          await fetchTasks()
        }
        return true
      } else {
        throw new Error(response.message || '更新任务失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const deleteTask = async (taskId: string) => {
    try {
      const response = await apiService.deleteTask(taskId)
      if (response.success) {
        await fetchTasks() // 重新获取任务列表
        selectedTaskIds.value.delete(taskId)
        return true
      } else {
        throw new Error(response.message || '删除任务失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const executeTask = async (taskId: string) => {
    try {
      // 更新任务状态为运行中
      const task = tasks.value.find(t => t.task_uid === taskId)
      if (task) {
        task.status = TASK_STATUS.RUNNING
        task.message = '正在执行...'
      }

      const response = await apiService.executeTask(taskId)
      if (!response.success) {
        throw new Error(response.message || '执行任务失败')
      }

      return response
    } catch (err) {
      // 恢复任务状态
      const task = tasks.value.find(t => t.task_uid === taskId)
      if (task) {
        task.status = TASK_STATUS.ERROR
        task.message = getErrorMessage(err)
      }
      
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const executeBatchTasks = async (taskIds: string[]) => {
    try {
      // 更新选中任务状态为运行中
      taskIds.forEach(taskId => {
        const task = tasks.value.find(t => t.task_uid === taskId)
        if (task) {
          task.status = TASK_STATUS.RUNNING
          task.message = '正在执行...'
        }
      })

      const response = await apiService.executeBatchTasks(taskIds)
      if (response.success) {
        return response.results || response.data?.results
      } else {
        throw new Error(response.message || '批量执行任务失败')
      }
    } catch (err) {
      // 恢复任务状态
      taskIds.forEach(taskId => {
        const task = tasks.value.find(t => t.task_uid === taskId)
        if (task) {
          task.status = TASK_STATUS.ERROR
          task.message = getErrorMessage(err)
        }
      })
      
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const deleteBatchTasks = async (taskIds: string[]) => {
    try {
      const response = await apiService.deleteBatchTasks(taskIds)
      if (response.success) {
        await fetchTasks() // 重新获取任务列表
        // 清除选中状态
        taskIds.forEach(id => selectedTaskIds.value.delete(id))
        return true
      } else {
        throw new Error(response.message || '批量删除任务失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const shareTask = async (taskId: string, options?: { password?: string, period?: number }) => {
    try {
      const response = await apiService.shareTask(taskId, options)
      if (response.success) {
        // 更新任务的分享信息
        const task = tasks.value.find(t => t.task_uid === taskId)
        if (task) {
          task.share_info = response.share_info || response.data?.share_info
        }
        return response.share_info || response.data?.share_info
      } else {
        throw new Error(response.message || '生成分享链接失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  const moveTask = async (taskId: string, newIndex: number) => {
    try {
      const response = await apiService.moveTask(taskId, newIndex)
      if (response.success) {
        await fetchTasks() // 重新获取任务列表
        return true
      } else {
        throw new Error(response.message || '移动任务失败')
      }
    } catch (err) {
      error.value = getErrorMessage(err)
      throw err
    }
  }

  // 轮询更新处理
  const handleTaskUpdate = (updatedTasks: Task[]) => {
    // 更新任务列表
    const sortedTasks = updatedTasks.sort((a, b) => (a.order || 0) - (b.order || 0))
    tasks.value = sortedTasks
  }

  // 选择操作
  const selectTask = (taskId: string) => {
    selectedTaskIds.value.add(taskId)
  }

  const unselectTask = (taskId: string) => {
    selectedTaskIds.value.delete(taskId)
  }

  const selectAllTasks = () => {
    tasks.value.forEach(task => {
      selectedTaskIds.value.add(task.task_uid)
    })
  }

  const clearSelection = () => {
    selectedTaskIds.value.clear()
  }

  const toggleTaskSelection = (taskId: string) => {
    if (selectedTaskIds.value.has(taskId)) {
      selectedTaskIds.value.delete(taskId)
    } else {
      selectedTaskIds.value.add(taskId)
    }
  }

  const clearError = () => {
    error.value = null
  }

  return {
    // 状态
    tasks,
    loading,
    error,
    selectedTaskIds,
    
    // 计算属性
    tasksByStatus,
    taskCategories,
    taskSavePaths,
    taskCronRules,
    taskRegexPatterns,
    taskRegexReplaces,
    getDefaultSavePath,
    taskStats,
    selectedTasks,
    
    // 操作方法
    fetchTasks,
    addTask,
    updateTask,
    deleteTask,
    executeTask,
    executeBatchTasks,
    deleteBatchTasks,
    shareTask,
    moveTask,
    handleTaskUpdate,
    
    // 选择操作
    selectTask,
    unselectTask,
    selectAllTasks,
    clearSelection,
    toggleTaskSelection,

    clearError
  }
})
