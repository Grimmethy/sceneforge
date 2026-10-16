"""Background work for the slow split steps (Auto-detect, Find people, Preview split).

A phone browser cuts a long request when its tab goes to the background (Find people takes 1-2 minutes), which shows up as
"Failed to fetch". So the page starts the step as a job here and polls /api/work/<id> with short requests; the job keeps running on
the server whether or not the phone is looking. Jobs run one at a time (each cut-out holds ~1.9 GB of model), results are kept
for an hour so a reloaded page can pick them up, and only the newest few are kept.
"""

import threading
import time
import uuid

KEEP_S = 3600
MAX_JOBS = 8

_jobs = {}
_lock = threading.Lock()
_one_at_a_time = threading.Lock()


def _prune(now):
    for jid in [j for j, v in _jobs.items() if now - v["started"] > KEEP_S]:
        del _jobs[jid]
    while len(_jobs) >= MAX_JOBS:
        del _jobs[min(_jobs, key=lambda j: _jobs[j]["started"])]


def start(fn, label=""):
    """Run fn() -> (payload dict, http status) on a thread. Returns the job id."""
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "label": label, "status": "queued", "started": time.time(), "finished": None, "result": None, "error": None}
    with _lock:
        _prune(job["started"])
        _jobs[jid] = job

    def go():
        with _one_at_a_time:
            job["status"] = "running"
            try:
                payload, code = fn()
                if code >= 400:
                    job["status"], job["error"] = "error", (payload or {}).get("error") or "the step failed"
                else:
                    job["status"], job["result"] = "done", payload
            except Exception as e:  # noqa: BLE001 -- whatever went wrong, the page must hear about it instead of polling forever
                job["status"], job["error"] = "error", str(e) or e.__class__.__name__
            job["finished"] = time.time()

    threading.Thread(target=go, daemon=True).start()
    return jid


def get(jid):
    """A copy of the job, or None. The (possibly large) result is only included once the job is done."""
    with _lock:
        job = _jobs.get(jid)
        if not job:
            return None
        out = {k: v for k, v in job.items() if k != "result"}
        if job["status"] == "done":
            out["result"] = job["result"]
        out["elapsed"] = round((job["finished"] or time.time()) - job["started"], 1)
        return out
