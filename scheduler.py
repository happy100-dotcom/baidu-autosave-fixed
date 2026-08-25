from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.triggers.cron import CronTrigger
from storage import BaiduStorage
from task_schema import convert_rules_to_cron_triggers
import json
import os
from loguru import logger
import sys
from notify import send as notify_send
from notify import push_config as notify_push_config
from utils import generate_transfer_notification
import time
from threading import Lock, Timer
import pytz
import datetime
import re
import copy

class TaskScheduler:
    instance = None
    
    def __init__(self, storage=None):
        self._execution_lock = Lock()
        self.storage = storage or BaiduStorage()
        self.scheduler = None
        self.is_running = False
        
        # 初始化默认调度列表
        self.default_schedule = self.storage.config.get('cron', {}).get('default_schedule', [])
        if isinstance(self.default_schedule, str):
            self.default_schedule = [self.default_schedule]
        elif not isinstance(self.default_schedule, list):
            self.default_schedule = []
        
        # 添加通知缓冲区和相关变量
        self._notification_buffer = {
            'success': [],
            'failed': [],
            'skipped': [],
            'transferred_files': {}
        }
        self._notification_lock = Lock()
        self._notification_timer = None
        self._notification_delay = 30  # 延迟30秒发送通知
        
        self._init_scheduler()
        self._init_notify()
        TaskScheduler.instance = self
        
    def _get_current_tasks(self):
        """获取当前的任务列表"""
        return self.storage.list_tasks()

    def _default_crons(self):
        schedules = self.storage.config.get('cron', {}).get('default_schedule', [])
        if isinstance(schedules, str):
            schedules = [item.strip() for item in schedules.split(';') if item.strip()]
        return schedules if isinstance(schedules, list) else []

    def _task_schedules(self, task):
        """Yield (rule_uid, cron, timezone) for a v2 task."""
        mode = task.get('schedule_mode')
        if mode == 'disabled':
            return []

        if mode == 'custom':
            if task.get('schedule_kind') == 'raw_cron':
                raw = str(task.get('raw_cron') or task.get('cron') or '').strip()
                return [('raw', raw, 'Asia/Shanghai')] if raw else []
            converted = convert_rules_to_cron_triggers(task.get('schedule_rules', []))
            return [
                (
                    task['schedule_rules'][index].get('rule_uid', f'rule{index}'),
                    cron,
                    timezone,
                )
                for index, (cron, timezone) in enumerate(converted)
            ]

        # Legacy task with an explicit cron remains custom until migrated.
        legacy_cron = str(task.get('cron') or '').strip()
        if mode is None and legacy_cron:
            return [('legacy', legacy_cron, 'Asia/Shanghai')]

        return [
            (f'inherit{index}', str(cron).strip(), 'Asia/Shanghai')
            for index, cron in enumerate(self._default_crons())
            if str(cron).strip()
        ]

    def _schedule_all_tasks(self, tasks):
        scheduled = 0
        for task in tasks:
            task_uid = task.get('task_uid')
            if not task_uid:
                logger.error(f"跳过缺少 task_uid 的任务: {task.get('name', '?')}")
                continue
            for rule_uid, cron_exp, timezone in self._task_schedules(task):
                trigger = CronTrigger.from_crontab(
                    convert_cron_weekday(cron_exp),
                    timezone=pytz.timezone(timezone),
                )
                self.scheduler.add_job(
                    self._execute_single_task,
                    trigger,
                    args=[{'task_uid': task_uid}],
                    id=f'task:{task_uid}:{rule_uid}',
                    replace_existing=True,
                )
                scheduled += 1
        self._add_quota_check_job()
        logger.info(f'调度器已加载 {scheduled} 个任务作业')

    def update_tasks(self):
        """更新所有任务的调度"""
        try:
            # 清除现有的任务调度
            self.scheduler.remove_all_jobs()
            
            self._schedule_all_tasks(self.storage.list_tasks())
            
        except Exception as e:
            logger.error(f"更新任务调度失败: {str(e)}")

    def start(self):
        """启动调度器"""
        try:
            if not self.scheduler:
                self._init_scheduler()
            
            # 直接启动调度器，因为任务已经在_init_scheduler中添加
            self.scheduler.start()
            self.is_running = True  # 设置运行状态
            logger.success("调度器已启动")
            
            current_time = datetime.datetime.now(pytz.timezone('Asia/Shanghai'))
            logger.info(f"当前时间: {current_time.strftime('%Y-%m-%d %H:%M:%S')}")
            
        except Exception as e:
            logger.error(f"启动调度器失败: {str(e)}")
            raise

    def _init_scheduler(self):
        """初始化调度器"""
        try:
            if self.scheduler and self.scheduler.running:
                self.scheduler.shutdown(wait=True)
                self.is_running = False  # 重置运行状态
            
            # 从 storage 获取调度器配置
            scheduler_config = self.storage.config.get('scheduler', {})
            
            # 使用单线程执行器
            executors = {
                'default': ThreadPoolExecutor(max_workers=scheduler_config.get('max_workers', 1))
            }
            
            # 配置作业存储
            jobstores = {
                'default': MemoryJobStore()
            }
            
            # 配置调度器
            job_defaults = {
                'coalesce': scheduler_config.get('coalesce', True),  # 堆积的任务只运行一次
                'max_instances': 1,  # 同一个任务同时只能有一个实例
                'misfire_grace_time': scheduler_config.get('misfire_grace_time', 3600)  # 错过执行的容错时间
            }
            
            # 创建调度器
            self.scheduler = BackgroundScheduler(
                executors=executors,
                jobstores=jobstores,
                job_defaults=job_defaults
            )
            self.is_running = False  # 初始化时设置为未运行状态
            
            self._schedule_all_tasks(self._get_current_tasks())
            
        except Exception as e:
            logger.error(f"初始化调度器失败: {str(e)}")
            raise

    def _load_config(self):
        """加载配置文件"""
        try:
            with open('config/config.json', 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"加载配置文件失败: {str(e)}")
            return None
            
    def _save_config(self):
        """保存配置文件"""
        try:
            with open('config/config.json', 'w', encoding='utf-8') as f:
                json.dump(self.storage.config, f, ensure_ascii=False, indent=4)
        except Exception as e:
            logger.error(f"保存配置文件失败: {str(e)}")

    def _execute_task_group(self, tasks=None):
        """执行任务组 - 这是执行默认定时任务的方法
        Args:
            tasks: 要执行的任务列表，如果为None则执行所有默认任务
        """
        try:
            logger.info(f"=== 开始执行定时任务组 === 时间: {time.strftime('%Y-%m-%d %H:%M:%S')} ===")
            
            results = {
                'success': [],
                'failed': [],
                'skipped': [],
                'transferred_files': {}
            }
            
            # 如果没有指定任务列表，获取所有没有自定义cron的任务
            if tasks is None:
                tasks = [t for t in self._get_current_tasks() if not t.get('cron')]
            
            for task in tasks:
                try:
                    task_name = task.get('name', task['url'])
                    logger.info(f"--- 开始处理任务: {task_name} ---")
                    
                    # 用于收集转存的文件
                    transferred_files = []
                    
                    def progress_callback(status, msg):
                        logger.info(f"转存进度 - {status}: {msg}")
                        # 从进度消息中提取转存文件信息
                        if status == 'info' and msg.startswith('添加文件:'):
                            # 提取完整的文件路径
                            file_path = msg.replace('添加文件:', '').strip()
                            # 保持文件的完整路径结构
                            transferred_files.append(file_path)
                    
                    # 执行转存
                    result = self.storage.transfer_share(
                        task['url'],
                        task.get('pwd'),
                        None,
                        task.get('save_dir'),
                        progress_callback,
                        task  # 传入完整的任务配置
                    )

                    if result.get('success'):
                        if result.get('skipped'):
                            logger.info(f"任务 {task_name} 无需更新（所有文件已存在）")
                            results['skipped'].append(task)
                        else:
                            logger.success(f"任务 {task_name} 执行成功")
                            results['success'].append(task)
                            if transferred_files:
                                # 按目录分组显示文件
                                files_by_dir = {}
                                for file_path in transferred_files:
                                    dir_path = os.path.dirname(file_path)
                                    if not dir_path:
                                        dir_path = '/'
                                    files_by_dir.setdefault(dir_path, []).append(os.path.basename(file_path))
                                
                                # 显示分组后的文件
                                for dir_path, files in files_by_dir.items():
                                    logger.info(f"转存到 {dir_path}:")
                                    for file in sorted(files):
                                        logger.info(f"  - {file}")
                                
                                results['transferred_files'][task['url']] = transferred_files
                    else:
                        error_msg = result.get('error', '未知错误')
                        logger.error(f"任务 {task_name} 转存失败：{error_msg}")
                        results['failed'].append(task)

                except Exception as e:
                    logger.error(f"执行任务 {task_name} 时发生错误: {str(e)}")
                    task['error'] = str(e)
                    results['failed'].append(task)
            
            # 将结果添加到通知缓冲区，而不是立即发送通知
            if results['success'] or results['failed']:
                self._add_to_notification_buffer(results)
            
            logger.info(f"=== 任务组执行完成 === 时间: {time.strftime('%Y-%m-%d %H:%M:%S')} ===")
            logger.info(f"成功: {len(results['success'])} 个, 跳过: {len(results['skipped'])} 个, 失败: {len(results['failed'])} 个")
                
        except Exception as e:
            logger.error(f"执行任务组失败: {str(e)}")

    def stop(self):
        """停止调度器"""
        try:
            # 取消通知定时器
            if self._notification_timer:
                self._notification_timer.cancel()
                self._notification_timer = None
            
            # 发送剩余的通知
            if self._notification_buffer['success'] or self._notification_buffer['failed']:
                self._send_buffered_notification()
            
            if self.scheduler and self.is_running:
                self.scheduler.shutdown()
                self.is_running = False
                logger.info("调度器已停止")
            else:
                logger.info("调度器未在运行")
        except Exception as e:
            logger.error(f"停止调度器失败: {str(e)}")
        finally:
            self.scheduler = None

    def update_task(self, task_url, cron_exp):
        """更新任务的调度时间
        Args:
            task_url: 任务URL
            cron_exp: 新的cron表达式
        """
        try:
            # 更新配置文件
            tasks = self.storage.config.get('baidu', {}).get('tasks', [])
            for task in tasks:
                if task.get('url') == task_url:
                    task['cron'] = cron_exp
                    task_order = task.get('order')
                    if task_order:
                        # 使用统一的任务ID格式
                        job_id = f"task_{task_order - 1}"
                        if self.scheduler.get_job(job_id):
                            self.scheduler.reschedule_job(
                                job_id,
                                trigger=CronTrigger.from_crontab(convert_cron_weekday(cron_exp), timezone=pytz.timezone('Asia/Shanghai'))
                            )
                            logger.success(f"已更新任务调度: {task_url} -> {cron_exp}")
                    break
            self._save_config()
            
        except Exception as e:
            logger.error(f"更新任务调度失败: {str(e)}")

    def update_default_schedule(self, schedules):
        """更新默认调度规则
        Args:
            schedules: 调度规则列表或字符串(多个规则用分号分隔)
        """
        try:
            if isinstance(schedules, str):
                schedules = [s.strip() for s in schedules.split(';') if s.strip()]
            
            # 更新本地变量
            self.default_schedule = schedules
            
            # 更新存储中的配置
            if 'cron' not in self.storage.config:
                self.storage.config['cron'] = {}
            self.storage.config['cron']['default_schedule'] = schedules
            self._save_config()
            
            # 重新调度任务
            self.update_tasks()
            logger.info(f"已更新默认调度规则: {schedules}")
            return True
        except Exception as e:
            logger.error(f"更新默认调度规则失败: {str(e)}")
            return False

    def remove_task(self, task_url):
        """从调度器中移除任务
        Args:
            task_url: 任务URL
        """
        try:
            # 先查找任务的order
            tasks = self.storage.config.get('baidu', {}).get('tasks', [])
            task = next((t for t in tasks if t.get('url') == task_url), None)
            
            if task and task.get('order'):
                task_order = task.get('order')
                base_job_id = f"task_{task_order - 1}"
                
                # 移除主任务
                if self.scheduler.get_job(base_job_id):
                    self.scheduler.remove_job(base_job_id)
                
                # 移除可能存在的默认定时任务(带索引)
                for i in range(10):  # 假设最多10个默认定时
                    job_id = f"{base_job_id}_{i}"
                    if self.scheduler.get_job(job_id):
                        self.scheduler.remove_job(job_id)
                
                logger.success(f"已移除任务: {task_url}")
            else:
                logger.warning(f"未找到要移除的任务: {task_url}")
        except Exception as e:
            logger.error(f"移除任务失败: {str(e)}")

    def _init_notify(self):
        """初始化通知配置"""
        try:
            notify_config = self.storage.config.get('notify', {})
            if notify_config and notify_config.get('enabled'):
                # 更新推送配置
                from notify import push_config, send as notify_send
                
                # 获取通知延迟时间配置
                self._notification_delay = notify_config.get('notification_delay', 30)
                logger.info(f"通知延迟时间设置为 {self._notification_delay} 秒")
                
                # 将通知配置应用到push_config
                # 1. 处理直接字段 (新格式)
                if 'direct_fields' in notify_config:
                    for key, value in notify_config.get('direct_fields', {}).items():
                        push_config[key] = value
                    logger.info("已加载直接通知字段配置")
                
                # 2. 处理通道结构 (旧格式，向后兼容)
                elif 'channels' in notify_config:
                    for channel, config in notify_config.get('channels', {}).items():
                        if channel == 'pushplus':
                            # 设置token
                            push_config['PUSH_PLUS_TOKEN'] = config.get('token')
                            # 如果有topic则设置，没有也不影响功能
                            if 'topic' in config:
                                push_config['PUSH_PLUS_USER'] = config.get('topic')
                    logger.info("已加载通道格式的通知配置")
                
                # 3. 处理自定义字段 (兼容旧版本)
                if 'custom_fields' in notify_config:
                    for key, value in notify_config.get('custom_fields', {}).items():
                        push_config[key] = value
                    logger.info("已加载自定义通知字段配置")
                
                logger.info("通知配置已加载完成")
            else:
                logger.debug("通知功能未启用")
        except Exception as e:
            logger.error(f"初始化通知配置失败: {str(e)}")

    def update_notify_config(self, notify_config):
        """更新通知配置"""
        if not self.config:
            self.config = {}
        self.config['notify'] = notify_config
        self._save_config()
        self._init_notify()
        logger.info("通知配置已更新")

    def _update_task_status(self, task_url, status, error_msg=''):
        """更新任务状态
        Args:
            task_url: 任务URL
            status: 状态 (success/failed/skipped)
            error_msg: 错误信息
        """
        try:
            tasks = self.config.get('baidu', {}).get('tasks', [])
            for task in tasks:
                if task['url'] == task_url:
                    task['status'] = status
                    if error_msg:
                        task['error'] = error_msg
                    elif 'error' in task:
                        del task['error']
                    break
            self._save_config()
        except Exception as e:
            logger.error(f"更新任务状态失败: {str(e)}")

    def _execute_single_task(self, task):
        """执行单个任务
        Args:
            task: 任务配置
        """
        # 使用锁防止同一任务被并发执行
        if not self._execution_lock.acquire(blocking=False):
            logger.warning(f"任务已在执行中，跳过此次执行: {task.get('name', task.get('url', '未知任务'))}")
            return False
            
        cancel_event = None
        task_uid = None
        try:
            # 获取最新的任务信息，优先使用稳定标识避免 order 变化后串任务
            tasks = self.storage.config['baidu']['tasks']
            task_uid = task.get('task_uid') if isinstance(task, dict) else None
            task_order = task.get('order') if isinstance(task, dict) else None

            current_task = self.storage.get_task_by_uid(task_uid)
            if current_task is None and not task_uid and task_order:
                current_task = next((t for t in tasks if t.get('order') == task_order), None)

            if not current_task:
                lookup = f"task_uid={task_uid}" if task_uid else f"order={task_order}"
                logger.error(f"未找到任务: {lookup}")
                return False

            cancel_event = self.storage.begin_task_run(task_uid)
            if cancel_event is None:
                logger.warning(f"任务已在其他执行器中运行，跳过: {task_uid}")
                return False

            current_task = copy.deepcopy(current_task)
            task_config = copy.deepcopy(current_task)
            task_config['_cancel_event'] = cancel_event

            task_order = current_task.get('order')
            if not task_order:
                logger.error(f"任务缺少order: {current_task.get('name', current_task.get('url', '未知任务'))}")
                return False
            task_id = task_order - 1  # 转换为前端使用的task_id
            task_name = current_task.get('name', f'任务{task_order}')
            run_id = self.storage.run_store.begin(
                task_uid, f'定时任务开始执行: {task_name}'
            ).get('run_id')
            logger.info(f"开始执行任务: {task_name}")
            logger.info(f"分享链接: {current_task.get('url', '')}")
            logger.info(f"保存目录: {current_task.get('save_dir', '')}")
            logger.info("")
            
            # 确保存储实例可用
            if not self.storage.is_valid():
                logger.warning("存储实例状态异常，尝试刷新登录状态")
                if not self.storage.refresh_login():
                    logger.error("刷新登录状态失败")
                    return False

            # 更新结果字典的结构
            results = {
                'success': [],
                'failed': [],
                'skipped': [],
                'transferred_files': {}
            }

            # 使用最新的任务信息执行
            def progress_callback(status, message, progress=None):
                logger.info(f"[{task_name}] {status}: {message}")
                self.storage.update_task_status(
                    task_uid, 'running', message, progress=progress, run_id=run_id
                )
                if status == 'info' and message.startswith('添加文件:'):
                    file_path = message.replace('添加文件:', '').strip()
                    task_url = current_task['url']
                    results['transferred_files'].setdefault(task_url, [])
                    results['transferred_files'][task_url].append(file_path)

            # 验证必要的任务信息
            if not current_task.get('url') or not current_task.get('save_dir'):
                error_msg = "任务缺少必要信息(url或save_dir)"
                logger.error(error_msg)
                self.storage.update_task_status(
                    task_uid, 'failed', error_msg, run_id=run_id
                )
                return False

            result = self.storage.transfer_share(
                current_task['url'],
                current_task.get('pwd', ''),  # 使用空字符串作为默认值
                None,
                current_task['save_dir'],
                progress_callback,
                task_config
            )
            
            # 更新任务状态和结果
            try:
                if result.get('cancelled'):
                    self.storage.update_task_status(
                        task_uid, 'cancelled', result.get('error', '任务已取消'),
                        run_id=run_id,
                    )
                    results['failed'].append(current_task)
                elif result.get('timed_out'):
                    self.storage.update_task_status(
                        task_uid, 'timed_out', result.get('error', '任务执行超时'),
                        run_id=run_id,
                    )
                    results['failed'].append(current_task)
                elif result.get('success'):
                    if result.get('skipped'):
                        self.storage.update_task_status(
                            task_uid,
                            'skipped',
                            '没有新文件需要转存',
                            run_id=run_id,
                        )
                    else:
                        self.storage.update_task_status(
                            task_uid,
                            'success',
                            '转存成功',
                            transferred_files=result.get('transferred_files', []),
                            run_id=run_id,
                        )
                        # 添加到成功列表
                        results['success'].append(current_task)
                        # 更新转存文件列表
                        if result.get('transferred_files'):
                            results['transferred_files'][current_task['url']] = result['transferred_files']
                else:
                    self.storage.update_task_status(
                        task_uid,
                        'failed',
                        result.get('error', '转存失败'),
                        run_id=run_id,
                    )
                    current_task['error'] = result.get('error')
                    results['failed'].append(current_task)
                
                # 直接发送通知
                if results['success'] or results['failed']:
                    try:
                        from notify import send as _notify_send
                        from utils import generate_transfer_notification as _gen_notify
                        _content = _gen_notify(results)
                        if _content.strip():
                            _notify_send("百度网盘自动追更", _content)
                            logger.info(f"通知已发送: {len(results['success'])} 成功, {len(results['failed'])} 失败")
                    except Exception as _ne:
                        logger.error(f"发送通知失败: {_ne}")
                
                return result.get('success', False)
                
            except Exception as e:
                logger.error(f"更新任务状态失败: {str(e)}")
                return False
            
        except Exception as e:
            logger.error(f"执行任务失败: {str(e)}")
            try:
                if task_uid:
                    self.storage.update_task_status(
                        task_uid, 'failed', str(e), run_id=locals().get('run_id')
                    )
                # 直接发送失败通知
                results = {
                    'success': [],
                    'failed': [task],
                    'transferred_files': {}
                }
                try:
                    from notify import send as _notify_send
                    from utils import generate_transfer_notification as _gen_notify
                    _content = _gen_notify(results)
                    if _content.strip():
                        _notify_send("百度网盘自动追更", _content)
                except Exception as _ne:
                    logger.error(f"发送通知失败: {_ne}")
            except:
                pass
            return False
        finally:
            if cancel_event is not None and task_uid:
                self.storage.finish_task_run(task_uid, cancel_event)
            # 释放锁
            self._execution_lock.release()

    def _add_to_notification_buffer(self, results):
        """将任务结果添加到通知缓冲区
        Args:
            results: 任务执行结果
        """
        with self._notification_lock:
            # 合并成功任务
            self._notification_buffer['success'].extend(results['success'])
            
            # 合并失败任务
            self._notification_buffer['failed'].extend(results['failed'])
            
            # 合并跳过任务
            self._notification_buffer['skipped'].extend(results.get('skipped', []))
            
            # 合并转存文件
            for url, files in results['transferred_files'].items():
                if url not in self._notification_buffer['transferred_files']:
                    self._notification_buffer['transferred_files'][url] = []
                self._notification_buffer['transferred_files'][url].extend(files)
            
            # 取消现有的定时器
            if self._notification_timer:
                self._notification_timer.cancel()
            
            # 创建新的定时器，延迟发送通知
            self._notification_timer = Timer(self._notification_delay, self._send_buffered_notification)
            self._notification_timer.daemon = True  # 设置为守护线程，避免阻止程序退出
            self._notification_timer.start()
            
            logger.info(f"已将任务结果添加到通知缓冲区，将在 {self._notification_delay} 秒后发送通知")

    def _send_buffered_notification(self):
        """发送缓冲区中的通知"""
        with self._notification_lock:
            if not (self._notification_buffer['success'] or self._notification_buffer['failed']):
                logger.info("通知缓冲区为空，无需发送通知")
                return
            
            try:
                notification_content = generate_transfer_notification(self._notification_buffer)
                if notification_content.strip():  # 只在有内容时发送通知
                    logger.info(f"准备发送汇总通知:\n{notification_content}")
                    notify_send("百度网盘自动追更", notification_content)
                    logger.info(f"通知发送成功，共 {len(self._notification_buffer['success'])} 个成功任务，{len(self._notification_buffer['failed'])} 个失败任务")
                else:
                    logger.warning("生成的通知内容为空，跳过发送")
            except Exception as e:
                logger.error(f"发送汇总通知失败: {str(e)}")
            finally:
                # 清空缓冲区
                self._notification_buffer = {
                    'success': [],
                    'failed': [],
                    'skipped': [],
                    'transferred_files': {}
                }
                self._notification_timer = None

    def _resolve_task_reference(self, task_ref):
        """按 task_uid/order/url 解析任务，兼容旧调用。"""
        current_task = self.storage.resolve_task(task_ref)
        if current_task is not None:
            return current_task

        if isinstance(task_ref, dict):
            return None

        return self.storage.resolve_task(url=task_ref)

    def update_task_schedule(self, task_ref, cron_exp=None):
        """更新任务调度"""
        try:
            current_task = self._resolve_task_reference(task_ref)

            if not current_task:
                logger.error(f"未找到任务: {task_ref}")
                return False

            # Rebuild from stable task_uid/rule_uid definitions.  Incremental
            # order-based job IDs are intentionally not supported.
            self.update_tasks()
            return True

        except Exception as e:
            logger.error(f"更新任务调度失败: {str(e)}")
            return False

    def sync_task_info(self, task_ref):
        """同步任务信息
        Args:
            task_ref: 任务引用（优先 task_uid，兼容 URL/order/任务对象）
        Returns:
            bool: 是否成功
        """
        try:
            current_task = self._resolve_task_reference(task_ref)

            if not current_task:
                logger.error(f"未找到任务: {task_ref}")
                return False

            # 更新任务调度
            return self.update_task_schedule(current_task, current_task.get('cron'))

        except Exception as e:
            logger.error(f"同步任务信息失败: {str(e)}")
            return False

    def add_single_task(self, task, schedule=None):
        """添加单个任务的调度
        Args:
            task: 任务配置
            schedule: 可选的定时规则，用于默认定时
        """
        try:
            cron_schedule = schedule or task.get('cron')
            if not cron_schedule:
                return
                
            task_order = task.get('order')
            if not task_order:
                logger.error(f"任务缺少order: {task.get('name', task.get('url', '未知任务'))}")
                return
                
            task_id = task_order - 1
            
            try:
                # 使用统一方法解析cron表达式
                trigger = CronTrigger.from_crontab(convert_cron_weekday(cron_schedule), timezone=pytz.timezone('Asia/Shanghai'))

                # 为默认定时任务添加索引
                job_id = f'task_{task_id}'
                if schedule:  # 使用默认定时
                    # 查找已有的默认定时任务数量
                    count = 0
                    while self.scheduler.get_job(f'{job_id}_{count}'):
                        count += 1
                    job_id = f'{job_id}_{count}'
                
                self.scheduler.add_job(
                    self._execute_single_task,
                    trigger,
                    args=[task],
                    id=job_id,
                    replace_existing=True
                )
                
                # 根据schedule参数判断是默认定时还是自定义定时
                schedule_type = "默认定时" if schedule else "自定义定时"
                logger.info(f"已添加{schedule_type}任务: {task.get('name', task.get('url', f'任务{task_order}'))}, 调度: {cron_schedule}")
            except Exception as e:
                logger.error(f"解析cron表达式失败 '{cron_schedule}': {str(e)}")
        except Exception as e:
            logger.error(f"添加任务调度失败 ({task.get('name', task.get('url', '未知任务'))}): {str(e)}")

    def _add_quota_check_job(self):
        """添加网盘容量检查任务"""
        try:
            # 获取容量检查配置
            quota_alert = self.storage.config.get('quota_alert', {})
            if not quota_alert.get('enabled', False):
                logger.info("网盘容量检查功能未启用")
                return
            
            # 获取检查时间表达式，默认每天00:00
            check_schedule = quota_alert.get('check_schedule', '0 0 * * *')
            
            # 添加定时任务
            self.scheduler.add_job(
                self._check_disk_quota,
                CronTrigger.from_crontab(convert_cron_weekday(check_schedule), timezone=pytz.timezone('Asia/Shanghai')),
                id='quota_check',
                replace_existing=True
            )
            logger.info(f"已添加网盘容量检查任务: {check_schedule}")
        except Exception as e:
            logger.error(f"添加网盘容量检查任务失败: {str(e)}")

    def _check_disk_quota(self):
        """检查网盘容量并发送通知"""
        try:
            logger.info("开始检查网盘容量")
            
            # 确保存储对象有效
            if not self.storage or not self.storage.is_valid():
                logger.error("存储对象无效或未登录")
                return
            
            # 获取用户信息和配额
            user_info = self.storage.get_user_info()
            if not user_info or 'quota' not in user_info:
                logger.error("无法获取用户配额信息")
                return
            
            # 获取配额信息
            quota = user_info['quota']
            total = quota.get('total', 0)
            used = quota.get('used', 0)
            
            if total <= 0:
                logger.error("获取到的总容量为0，无法计算使用比例")
                return
            
            # 计算使用比例
            used_percent = round(used / total * 100, 2)
            
            # 转换为GB并保留2位小数
            total_gb = round(total / (1024**3), 2)
            used_gb = round(used / (1024**3), 2)
            
            # 获取阈值
            quota_alert = self.storage.config.get('quota_alert', {})
            threshold = quota_alert.get('threshold_percent', 90)
            
            # 记录日志
            logger.info(f"网盘容量检查: 已使用 {used_gb}GB/{total_gb}GB ({used_percent}%), 阈值: {threshold}%")
            
            # 检查是否超过阈值
            if used_percent >= threshold:
                # 获取用户名
                username = user_info.get('user_name', self.storage.config['baidu'].get('current_user', '未知用户'))
                
                # 构建通知内容
                title = f"网盘容量不足 - {username}"
                content = f"""
## 网盘容量不足

**用户**: {username}  
**已使用**: {used_gb}GB / {total_gb}GB  
**使用比例**: {used_percent}%  
**警告阈值**: {threshold}%  

您的百度网盘空间使用量已超过设定阈值，请及时清理不必要的文件，以免影响正常使用。
"""
                
                # 直接发送容量警告通知，不使用缓冲区
                # 因为容量警告是独立的重要通知，不应与普通任务通知合并
                notify_send(title, content)
                logger.warning(f"已发送网盘容量警告通知: {used_percent}% >= {threshold}%")
            else:
                logger.info(f"网盘容量正常: {used_percent}% < {threshold}%")
                
        except Exception as e:
            logger.error(f"检查网盘容量失败: {str(e)}")

def convert_cron_weekday(cron_exp):
    """
    转换cron表达式中的星期几字段，适配APScheduler的映射规则
    标准cron: 0或7=周日, 1=周一, ..., 6=周六
    APScheduler: 0=周一, 1=周二, ..., 6=周日
    
    转换规则:
    - 使用英文简写 (sun, mon, tue, wed, thu, fri, sat) 不变
    - 数字 0 转为 6 (周日)
    - 数字 7 转为 6 (周日)
    - 数字 1-6 转为 0-5 (周一到周六，减1)
    """
    if not cron_exp or not isinstance(cron_exp, str):
        return cron_exp
        
    parts = cron_exp.strip().split()
    if len(parts) != 5:  # 标准cron表达式有5个字段
        return cron_exp
        
    dow_field = parts[4]  # 第5个字段是星期几 (0-7)
    
    # 如果包含英文简写，不做转换
    if re.search(r'[a-zA-Z]', dow_field):
        return cron_exp
    
    # 处理复杂表达式 (例如: 1-5,0 或 */2)
    new_dow = []
    for item in dow_field.split(','):
        if '/' in item:  # 处理 */2 这样的格式
            interval_parts = item.split('/')
            if interval_parts[0] == '*':
                new_dow.append(item)  # 保持不变
            else:
                # 这里可能需要更复杂的处理，暂时保持不变
                new_dow.append(item)
        elif '-' in item:  # 处理 1-5 这样的范围
            range_parts = item.split('-')
            start = int(range_parts[0])
            end = int(range_parts[1])
            # 转换范围边界
            if start == 0 or start == 7:  # 0和7都表示周日
                start = 6  # APScheduler中6表示周日
            else:
                start = start - 1  # 其他天减1
                
            if end == 0 or end == 7:  # 0和7都表示周日
                end = 6  # APScheduler中6表示周日
            else:
                end = end - 1  # 其他天减1
                
            new_dow.append(f"{start}-{end}")
        else:  # 处理单个数字
            try:
                day = int(item)
                if day == 0 or day == 7:  # 0和7都表示周日
                    new_dow.append('6')  # APScheduler中6表示周日
                else:
                    new_dow.append(str(day - 1))  # 其他天减1
            except ValueError:
                new_dow.append(item)  # 非数字，保持不变
    
    # 替换原表达式中的星期几字段
    parts[4] = ','.join(new_dow)
    return ' '.join(parts)

def main():
    """命令行入口"""
    import argparse
    import time
    
    parser = argparse.ArgumentParser(description='定时任务管理工具')
    parser.add_argument('action', choices=['start', 'stop', 'update-task', 'update-default'],
                       help='要执行的操作')
    parser.add_argument('--cron', help='新的cron表达式')
    parser.add_argument('--url', help='要更新的任务URL')
    
    args = parser.parse_args()
    scheduler = TaskScheduler()
    
    if args.action == 'start':
        scheduler.start()
        try:
            # 保持程序运行
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            scheduler.stop()
    elif args.action == 'stop':
        scheduler.stop()
    elif args.action == 'update-task':
        if not args.url or not args.cron:
            logger.error("更新任务需要提供任务URL和新的cron表达式")
            return
        scheduler.update_task(args.url, args.cron)
    elif args.action == 'update-default':
        if not args.cron:
            logger.error("更新默认调度需要提供新的cron表达式")
            return
        scheduler.update_default_schedule(args.cron)

if __name__ == '__main__':
    main()
