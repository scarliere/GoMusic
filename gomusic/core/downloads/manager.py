"""Single-worker download queue with observable progress."""

import logging
import queue
import sqlite3
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass


@dataclass
class DownloadJob:
    id: str
    url: str
    title: str
    status: str = "queued"
    progress: float = 0
    speed: str = ""
    eta: str = ""
    track_id: int | None = None
    error: str = ""


class DownloadManager:
    """Run download jobs sequentially in one background worker."""

    def __init__(self, downloader: Callable, on_change: Callable[[list[dict]], None], cleanup_delay: float = 8, *, store=None, on_complete: Callable[[int], None] | None = None):
        self.downloader = downloader
        self.on_change = on_change
        self.on_complete = on_complete
        self.jobs: dict[str, DownloadJob] = {}
        self.pending: queue.Queue[str] = queue.Queue()
        self.lock = threading.Lock()
        self.cleanup_delay = cleanup_delay
        self.store = store
        if store:
            with store.connect() as db:
                db.execute("""UPDATE download_history SET status='failed', error='Interrupted by server restart'
                              WHERE status='queued'""")
                for row in db.execute("SELECT * FROM download_history WHERE status='failed' AND dismissed=0 ORDER BY rowid"):
                    job = DownloadJob(row["id"], row["url"], row["title"], status="failed", error=row["error"])
                    self.jobs[job.id] = job
        threading.Thread(target=self._worker, daemon=True, name="gomusic-downloads").start()

    def history(self) -> list[dict]:
        with self.store.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT title, status, updated_at FROM download_history
                WHERE status!='queued' ORDER BY updated_at DESC, rowid DESC LIMIT 50
            """)]

    def _record(self, job, status, error="", dismissed=False):
        if self.store:
            retryable = status in {"queued", "failed"} and not dismissed
            with self.store.connect() as db:
                db.execute("""INSERT INTO download_history(id,title,url,status,error,dismissed)
                              VALUES (?,?,?,?,?,?)
                              ON CONFLICT(id) DO UPDATE SET status=excluded.status, url=excluded.url, error=excluded.error,
                              dismissed=excluded.dismissed, updated_at=CURRENT_TIMESTAMP""",
                           (job.id, job.title, job.url if retryable else '', status, error if retryable else '', dismissed))

    def enqueue(self, url: str, title: str) -> dict:
        job = DownloadJob(uuid.uuid4().hex, url, title)
        with self.lock:
            self._record(job, "queued")
            self.jobs[job.id] = job
            self.pending.put(job.id)
        self._notify()
        return asdict(job)

    def snapshot(self) -> list[dict]:
        with self.lock:
            return [asdict(job) for job in self.jobs.values()]

    def retry(self, job_id: str) -> dict | None:
        with self.lock:
            old = self.jobs.get(job_id)
            if not old or old.status != "failed":
                return None
            job = DownloadJob(old.id, old.url, old.title)
            self._record(job, "queued")
            del self.jobs[job_id]
            self.jobs[job_id] = job
            self.pending.put(job_id)
        self._notify()
        return asdict(job)

    def cancel(self, job_id: str) -> bool:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.status != "queued":
                return False
            self._record(job, "cancelled")
            del self.jobs[job_id]
        self._notify()
        return True

    def dismiss(self, job_id: str) -> bool:
        """Remove one finished job without affecting active or queued work."""
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None or job.status not in {"completed", "failed"}:
                return False
            if job.status == "failed":
                self._record(job, job.status, job.error, dismissed=True)
            del self.jobs[job_id]
        self._notify()
        return True

    def _schedule_cleanup(self, job_id: str) -> None:
        timer = threading.Timer(self.cleanup_delay, self.dismiss, args=(job_id,))
        timer.daemon = True
        timer.start()

    def _update(self, job: DownloadJob, **changes) -> None:
        with self.lock:
            if changes.get("status") in {"completed", "failed"}:
                try:
                    self._record(job, changes["status"], changes.get("error", ""))
                except sqlite3.Error:
                    logging.exception("Could not save download result")
            for key, value in changes.items():
                setattr(job, key, value)
        self._notify()

    def _notify(self) -> None:
        self.on_change(self.snapshot())

    def _worker(self) -> None:
        while True:
            job_id = self.pending.get()
            try:
                with self.lock:
                    job = self.jobs.get(job_id)
                    if job is None:
                        continue
                    job.status = "downloading"
                self._notify()
                track_id = self.downloader(job, lambda **values: self._update(job, **values))
                self._update(job, status="completed", progress=100, speed="", eta="", track_id=track_id)
                self._schedule_cleanup(job.id)
                if self.on_complete:
                    try:
                        self.on_complete(track_id)
                    except Exception:
                        logging.exception("Could not schedule follow-up for completed download")
            except Exception as error:
                self._update(job, status="failed", error=str(error), speed="", eta="")
            finally:
                self.pending.task_done()
