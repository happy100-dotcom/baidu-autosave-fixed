import copy
import json
import os
import sys
import tempfile
import threading
import types
import unittest

# The production image installs loguru.  Keep these dependency-light unit tests
# runnable in source-only CI as well.
try:
    import loguru  # noqa: F401
except ModuleNotFoundError:
    class _NullLogger:
        def __getattr__(self, _name):
            return lambda *args, **kwargs: None
    sys.modules['loguru'] = types.SimpleNamespace(logger=_NullLogger())

from path_utils import (
    is_share_path_selected,
    normalize_remote_path,
    safe_join_save_dir,
    single_selected_directory_root,
)
from config_manager import ConfigManager
from run_store import RunStore
from task_runtime import ActiveTaskRegistry
from task_schema import (
    convert_rules_to_cron_triggers,
    create_default_task,
    migrate_v1_to_v2,
    validate_task,
)


class TaskSchemaTests(unittest.TestCase):
    def test_default_task_is_v2_and_valid(self):
        task = create_default_task('https://pan.baidu.com/s/example', '/资源')
        self.assertEqual([], validate_task(task))
        self.assertEqual('idle', task['status'])
        self.assertEqual(1800, task['timeout_seconds'])

    def test_multi_weekday_multi_rule_conversion(self):
        rules = [
            {'rule_uid': 'morning', 'weekdays': [1, 3, 5], 'time': '08:30', 'timezone': 'Asia/Shanghai'},
            {'rule_uid': 'night', 'weekdays': [2, 7], 'time': '21:05', 'timezone': 'Asia/Shanghai'},
        ]
        task = create_default_task(
            'https://pan.baidu.com/s/example', '/资源',
            schedule_mode='custom', schedule_rules=rules,
        )
        self.assertEqual([], validate_task(task))
        self.assertEqual(
            [('30 8 * * 1,3,5', 'Asia/Shanghai'), ('5 21 * * 0,2', 'Asia/Shanghai')],
            convert_rules_to_cron_triggers(rules),
        )

    def test_selected_mode_requires_canonical_entries(self):
        task = create_default_task('https://pan.baidu.com/s/example', '/资源')
        task['selection_mode'] = 'selected'
        task['selected_items'] = [{'path': '../escape', 'kind': 'file'}]
        self.assertTrue(any('selected_items' in error for error in validate_task(task)))

    def test_timeout_range_is_enforced(self):
        task = create_default_task('https://pan.baidu.com/s/example', '/资源')
        task['timeout_seconds'] = 1
        self.assertIn('timeout_seconds must be between 30 and 86400', validate_task(task))

    def test_migration_keeps_complex_cron_losslessly(self):
        config = {
            'baidu': {
                'tasks': [{
                    'url': 'https://pan.baidu.com/s/example',
                    'save_dir': '/资源',
                    'cron': '*/10 8-20 * * 1-5',
                }]
            }
        }
        result = migrate_v1_to_v2(config)
        self.assertTrue(result['success'], result['log'])
        migrated = result['config']['baidu']['tasks'][0]
        self.assertEqual('raw_cron', migrated['schedule_kind'])
        self.assertEqual('*/10 8-20 * * 1-5', migrated['raw_cron'])


class PathAndSelectionTests(unittest.TestCase):
    def test_save_name_is_one_safe_subdirectory(self):
        self.assertEqual('/我的资源/电影/新剧集', safe_join_save_dir('/我的资源/电影', '新剧集'))
        self.assertEqual('/我的资源/动漫/凡人修仙传', safe_join_save_dir('/我的资源/动漫/凡人修仙传', '凡人修仙传'))
        with self.assertRaises(ValueError):
            safe_join_save_dir('/我的资源', '../逃逸')

    def test_remote_path_uses_posix_rules(self):
        self.assertEqual('/我的资源/电影', normalize_remote_path('我的资源//电影/'))

    def test_directory_selection_includes_descendants_only(self):
        selected = [{'path': '剧集/第一季', 'kind': 'dir'}]
        self.assertTrue(is_share_path_selected('剧集/第一季/01.mp4', 'selected', selected))
        self.assertFalse(is_share_path_selected('剧集/第二季/01.mp4', 'selected', selected))

    def test_checked_directory_descendants_collapse_to_one_root(self):
        selected = [
            {'path': '凡人修仙传', 'kind': 'dir'},
            {'path': '凡人修仙传/01-99', 'kind': 'dir'},
            {'path': '凡人修仙传/01-99/01.mp4', 'kind': 'file'},
        ]
        self.assertEqual('凡人修仙传', single_selected_directory_root(selected))
        selected.append({'path': '其他.mp4', 'kind': 'file'})
        self.assertIsNone(single_selected_directory_root(selected))

    def test_flatten_collision_key_detects_duplicate_basenames(self):
        sources = ['甲/同名.mp4', '乙/同名.mp4']
        destinations = [source.rsplit('/', 1)[-1] for source in sources]
        self.assertNotEqual(len(destinations), len(set(destinations)))


class RunStoreTests(unittest.TestCase):
    def test_stale_run_cannot_overwrite_new_run(self):
        store = RunStore()
        first = store.begin('task-1')
        second = store.begin('task-1')
        store.update('task-1', 'failed', 'old failure', run_id=first['run_id'])
        state = store.get('task-1')
        self.assertEqual(second['run_id'], state['run_id'])
        self.assertEqual('running', state['status'])

    def test_updates_are_thread_safe(self):
        store = RunStore()
        run_id = store.begin('task-1')['run_id']
        threads = [
            threading.Thread(
                target=store.update,
                args=('task-1', 'running'),
                kwargs={'message': f'progress-{index}', 'run_id': run_id},
            )
            for index in range(20)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual('running', store.get('task-1')['status'])

    def test_overlay_does_not_mutate_persistent_task(self):
        store = RunStore()
        task = {'task_uid': 'task-1', 'status': 'idle', 'message': ''}
        original = copy.deepcopy(task)
        store.begin('task-1')
        self.assertEqual('running', store.overlay(task)['status'])
        self.assertEqual(original, task)


class ActiveTaskRegistryTests(unittest.TestCase):
    def test_duplicate_run_is_rejected_and_cancel_sets_event(self):
        registry = ActiveTaskRegistry()
        event = registry.begin('task-1')
        self.assertIsNotNone(event)
        self.assertIsNone(registry.begin('task-1'))
        self.assertTrue(registry.cancel('task-1'))
        self.assertTrue(event.is_set())
        self.assertTrue(registry.finish('task-1', event))
        self.assertFalse(registry.is_active('task-1'))


class ConfigManagerTests(unittest.TestCase):
    def setUp(self):
        ConfigManager._instance = None

    def tearDown(self):
        ConfigManager._instance = None

    def test_invalid_import_changes_neither_memory_nor_disk(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'config.json')
            manager = ConfigManager(path)
            before = manager.config
            invalid = copy.deepcopy(before)
            invalid['baidu']['tasks'] = [{'url': '', 'save_dir': ''}]
            with self.assertRaises(ValueError):
                manager.import_and_save_config(invalid)
            self.assertEqual(before, manager.config)
            with open(path, 'r', encoding='utf-8') as handle:
                self.assertEqual(before, json.load(handle))

    def test_config_file_permissions_are_private(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'config.json')
            ConfigManager(path)
            self.assertEqual(0o600, os.stat(path).st_mode & 0o777)


if __name__ == '__main__':
    unittest.main()
