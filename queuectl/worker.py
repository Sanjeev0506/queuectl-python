# queuectl/worker.py
import subprocess
import time
import threading
import signal
import sys
from . import models

# default base for exponential backoff (can be read from config)
DEFAULT_BACKOFF_BASE = 2

_shutdown = False

def _handle_sigint(signum, frame):
    global _shutdown
    print("[worker] Received shutdown signal, finishing current job then exiting...")
    _shutdown = True

# register signals
signal.signal(signal.SIGINT, _handle_sigint)
signal.signal(signal.SIGTERM, _handle_sigint)

def exponential_backoff(base, attempts):
    # attempts should be >=1 for first retry (we'll call with attempts after increment)
    # formula: delay = base ** attempts
    try:
        b = float(base)
    except Exception:
        b = DEFAULT_BACKOFF_BASE
    return b ** attempts

def run_job(job, config_backoff_base=None):
    job_id = job["id"]
    cmd = job["command"]
    print(f"[worker] Executing job {job_id}: {cmd}")
    try:
        res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if res.returncode == 0:
            if res.stdout:
                print(res.stdout.strip())
            models.update_job_after_success(job_id)
            return "completed"
        else:
            # failure path
            err = res.stderr.strip() if res.stderr else f"exit({res.returncode})"
            print(f"[worker] Job {job_id} failed: {err}")
            # update attempts - we need current attempts value; models.fetch_pending_job returned snapshot
            # read current attempts from DB to be safe
            with models.conn_cursor() as (conn, cur):
                cur.execute("SELECT attempts, max_retries FROM jobs WHERE id=?", (job_id,))
                r = cur.fetchone()
                if not r:
                    # job might have been removed/moved already
                    return "missing"
                attempts = r["attempts"] + 1
                max_retries = r["max_retries"]

            if attempts >= max_retries:
                # move to dlq with reason
                models.move_job_to_dlq(job_id, reason=err)
                print(f"[worker] Job {job_id} moved to DLQ after {attempts} attempts.")
                return "dead"
            else:
                base = config_backoff_base if config_backoff_base is not None else models.get_config("backoff_base", DEFAULT_BACKOFF_BASE)
                try:
                    base_val = float(base)
                except Exception:
                    base_val = DEFAULT_BACKOFF_BASE
                delay = exponential_backoff(base_val, attempts)
                models.schedule_retry(job_id, attempts, backoff_seconds=delay)
                print(f"[worker] Job {job_id} scheduled retry #{attempts} in {delay:.1f}s")
                return "retry"

    except Exception as e:
        print(f"[worker] Exception while running job {job_id}: {e}")
        # fallback: increment attempts and maybe DLQ
        with models.conn_cursor() as (conn, cur):
            cur.execute("SELECT attempts, max_retries FROM jobs WHERE id=?", (job_id,))
            r = cur.fetchone()
            if not r:
                return "missing"
            attempts = r["attempts"] + 1
            max_retries = r["max_retries"]
        if attempts >= max_retries:
            models.move_job_to_dlq(job_id, reason=str(e))
            return "dead"
        else:
            delay = exponential_backoff(DEFAULT_BACKOFF_BASE, attempts)
            models.schedule_retry(job_id, attempts, backoff_seconds=delay)
            return "retry"


def worker_loop(worker_id=1):
    print(f"[Worker-{worker_id}] started")
    backoff_base = models.get_config("backoff_base", DEFAULT_BACKOFF_BASE)
    while True:
        if _shutdown:
            print(f"[Worker-{worker_id}] shutting down (no new jobs will be started).")
            break
        job = models.fetch_pending_job_atomic()
        if not job:
            time.sleep(1.0)
            continue
        # run job (blocks until finished)
        run_job(job, config_backoff_base=backoff_base)
        # small sleep to yield
        time.sleep(0.1)

def start_workers(count=1):
    threads = []
    for i in range(count):
        t = threading.Thread(target=worker_loop, args=(i+1,), daemon=True)
        t.start()
        threads.append(t)
    try:
        # join threads to keep main alive
        for t in threads:
            while t.is_alive():
                t.join(timeout=1.0)
    except KeyboardInterrupt:
        print("[main] KeyboardInterrupt, shutting down workers...")
        # signal handler will flip _shutdown; threads will stop after current job
