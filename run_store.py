"""Thread-safe task run state, separated from persistent configuration."""

import copy
import threading
import time
import uuid

from task_schema import VALID_STATUSES


class RunStore:
    def __init__(self):
        self._states = {}
        self._lock = threading.RLock()

    def begin(self, task_uid, message='正在执行任务'):
        if not task_uid:
            raise ValueError('task_uid is required')
        run_id = uuid.uuid4().hex
        now = int(time.time())
        with self._lock:
            self._states[task_uid] = {
                'run_id': run_id,
                'status': 'running',
                'message': message,
                'last_run': now,
                'started_at': now,
                'progress': {
                    'step': 0,
                    'total_steps': 4,
                    'code': 'starting',
                    'percent': 0,
                },
            }
            return copy.deepcopy(self._states[task_uid])

    def update(self, task_uid, status, message=None, error=None,
               transferred_files=None, progress=None, run_id=None):
        if not task_uid:
            raise ValueError('task_uid is required')
        if status not in VALID_STATUSES:
            raise ValueError(f'Invalid status: {status}')

        now = int(time.time())
        with self._lock:
            state = self._states.setdefault(task_uid, {})
            current_run_id = state.get('run_id')
            if run_id is not None and current_run_id and run_id != current_run_id:
                # A previous worker finished after a newer run started.  Ignore
                # the stale update so it cannot overwrite the current status.
                return copy.deepcopy(state)
            if run_id is not None and not current_run_id:
                state['run_id'] = run_id
            state['status'] = status
            state['last_run'] = now
            if status == 'running':
                state.setdefault('started_at', now)
                state.pop('finished_at', None)
            else:
                state['finished_at'] = now
            if message is not None:
                state['message'] = message
            if error is not None:
                state['error'] = error
            elif status in ('running', 'success', 'skipped'):
                state.pop('error', None)
            if transferred_files is not None:
                state['transferred_files'] = copy.deepcopy(transferred_files)
            if progress is not None:
                state['progress'] = copy.deepcopy(progress)
            return copy.deepcopy(state)

    def get(self, task_uid):
        with self._lock:
            return copy.deepcopy(self._states.get(task_uid, {}))

    def overlay(self, task):
        result = copy.deepcopy(task)
        if result.get('task_uid'):
            result.update(self.get(result['task_uid']))
        return result

    def remove(self, task_uid):
        with self._lock:
            self._states.pop(task_uid, None)
