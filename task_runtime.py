"""Thread-safe runtime state for cancellable task executions."""

from threading import Event, Lock


class ActiveTaskRegistry:
    """Track one active cancellation event per stable task UID."""

    def __init__(self):
        self._lock = Lock()
        self._events = {}

    def begin(self, task_uid):
        """Register a run, or return ``None`` when the task is already active."""
        if not task_uid:
            raise ValueError('task_uid is required')
        with self._lock:
            if task_uid in self._events:
                return None
            event = Event()
            self._events[task_uid] = event
            return event

    def cancel(self, task_uid):
        """Request cooperative cancellation for an active task."""
        with self._lock:
            event = self._events.get(task_uid)
        if event is None:
            return False
        event.set()
        return True

    def finish(self, task_uid, event):
        """Remove a run only when *event* still owns the registry entry."""
        with self._lock:
            if self._events.get(task_uid) is event:
                del self._events[task_uid]
                return True
        return False

    def is_active(self, task_uid):
        with self._lock:
            return task_uid in self._events
