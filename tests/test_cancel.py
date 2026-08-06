# -*- coding: utf-8 -*-
"""Focused tests for the cooperative task-cancellation path and edit-field
preservation.  These tests stub out ``baidupcs_py`` so they stay dependency-light.
"""

import sys
import types
import unittest
from threading import Event


def _install_baidupcs_stub():
    """Provide a minimal importable ``baidupcs_py`` before importing storage."""
    if 'baidupcs_py' in sys.modules:
        return
    pkg = types.ModuleType('baidupcs_py')
    sub = types.ModuleType('baidupcs_py.baidupcs')
    errors = types.ModuleType('baidupcs_py.baidupcs.errors')

    class BaiduPCSApi:
        def __init__(self, *args, **kwargs):
            pass

    class BaiduPCSError(Exception):
        pass

    sub.BaiduPCSApi = BaiduPCSApi
    errors.BaiduPCSError = BaiduPCSError
    sub.errors = errors
    pkg.baidupcs = sub
    sys.modules['baidupcs_py'] = pkg
    sys.modules['baidupcs_py.baidupcs'] = sub
    sys.modules['baidupcs_py.baidupcs.errors'] = errors


_install_baidupcs_stub()

from storage import BaiduStorage, TaskCancelledError, api_retry  # noqa: E402


class CancelExceptionTests(unittest.TestCase):
    def test_raise_if_cancelled_uses_dedicated_exception(self):
        event = Event()
        event.set()
        with self.assertRaises(TaskCancelledError):
            BaiduStorage._raise_if_cancelled(event)
        # Not set -> no exception
        BaiduStorage._raise_if_cancelled(Event())
        BaiduStorage._raise_if_cancelled(None)

    def test_wait_or_timeout_raises_dedicated_exception_when_cancelled(self):
        event = Event()
        event.set()
        with self.assertRaises(TaskCancelledError):
            BaiduStorage._wait_or_timeout(event, 30)
        # Timeout elapses without cancellation -> no exception
        BaiduStorage._wait_or_timeout(Event(), 0.01)
        BaiduStorage._wait_or_timeout(None, 0.01)

    def test_api_retry_never_retries_cancellation(self):
        calls = []

        @api_retry(max_retries=3, delay_range=(0.001, 0.001))
        def boom():
            calls.append(1)
            raise TaskCancelledError('任务已取消')

        with self.assertRaises(TaskCancelledError):
            boom()
        self.assertEqual(1, len(calls), "cancellation must not be retried")

    def test_transfer_share_returns_cancelled_when_event_pre_set(self):
        storage_obj = object.__new__(BaiduStorage)
        storage_obj.config = {
            'baidu': {
                'current_user': 'admin',
                'users': {'admin': {'cookies': 'BDUSS=abc; STOKEN=def'}},
            },
            'file_operations': {'task_timeout_seconds': 1800},
        }
        storage_obj.last_request_time = 0
        storage_obj.min_request_interval = 0
        storage_obj._user_info_cache = None
        storage_obj._user_info_cache_time = 0
        storage_obj._cache_ttl = 0

        cancel_event = Event()
        cancel_event.set()
        result = storage_obj.transfer_share(
            'https://pan.baidu.com/s/example',
            task_config={'_cancel_event': cancel_event},
        )
        self.assertTrue(result.get('cancelled'))
        self.assertFalse(result.get('timed_out'))
        self.assertEqual('任务已取消', result.get('error'))


class UpdateFieldPreservationTests(unittest.TestCase):
    def test_merge_optional_field(self):
        from web_app import _merge_optional_field  # noqa: E402
        # Empty submitted value keeps the existing non-empty value.
        self.assertEqual('原分类', _merge_optional_field('原分类', ''))
        self.assertEqual('原分类', _merge_optional_field('原分类', '   '))
        # Non-empty submitted value replaces.
        self.assertEqual('新分类', _merge_optional_field('原分类', '新分类'))
        # Both empty stays empty.
        self.assertEqual('', _merge_optional_field('', ''))
        # Missing key (None) also keeps existing value.
        self.assertEqual('1234', _merge_optional_field('1234', None))

    def test_feature_task_fields_preserves_save_name(self):
        from web_app import _feature_task_fields  # noqa: E402
        existing = {'save_name': '凡人修仙传', 'raw_cron': '0 19 * * 6'}
        fields = _feature_task_fields({}, existing=existing)
        self.assertEqual('凡人修仙传', fields['save_name'])
        self.assertEqual('0 19 * * 6', fields['raw_cron'])
        # Fresh add without existing keeps submitted value.
        fields2 = _feature_task_fields({'save_name': '新名字'})
        self.assertEqual('新名字', fields2['save_name'])


if __name__ == '__main__':
    unittest.main()
