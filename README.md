# 🚀 QueueCTL — CLI Background Job Queue System (Python + SQLite)

QueueCTL is a **CLI-based background job queue system** written in Python.
It allows you to **enqueue shell commands**, process them with **multiple worker threads**, supports **automatic retries with exponential backoff**, and maintains a **Dead Letter Queue (DLQ)** for jobs that fail permanently.

---

## 🧠 Overview

This project is part of a backend developer internship assignment.
The goal is to build a **minimal but production-style job queue** that can:

* Enqueue and manage background jobs
* Run multiple workers in parallel
* Retry failed jobs automatically
* Move permanently failed jobs to a **DLQ**
* Persist jobs across restarts (using SQLite)
* Offer a clean, easy-to-use **CLI interface**

---

## 🧹 Tech Stack

* **Language:** Python 3.8+
* **Database:** SQLite (for persistent job storage)
* **Interface:** Command-Line (CLI)
* **Platform Tested On:** Windows PowerShell

---

## ⚙️ Features

✅ CLI commands: `enqueue`, `list`, `status`, `worker`, `dlq`, `config`
✅ Multiple workers (threaded)
✅ Exponential backoff retry mechanism
✅ Persistent storage (SQLite)
✅ Dead Letter Queue for permanently failed jobs
✅ Windows & Linux compatible
✅ Configurable retry/backoff behavior
✅ Graceful shutdown for workers

---

## 🗂️ Project Structure

```
queuectl-python/
├── queuectl/
│   ├── __init__.py
│   ├── cli.py          # CLI entry point
│   ├── models.py       # Database + Job handling logic
│   ├── worker.py       # Worker threads and processing logic
│
├── enqueue_job.py      # Helper script to enqueue jobs safely
├── enqueue.ps1         # PowerShell wrapper for easier enqueueing
├── queuectl.db         # SQLite database (auto-created)
└── README.md
```

---

## 🧰 Setup Instructions (Windows)

1. **Clone or copy** the project folder:

   ```powershell
   cd E:\
   git clone <your-repo-url> queuectl-python
   cd queuectl-python
   ```

2. **Create and activate a virtual environment:**

   ```powershell
   python -m venv flam
   .\flam\Scripts\Activate.ps1
   ```

3. **Install dependencies (if any):**
   Currently, QueueCTL uses only Python’s standard library — no extra installs required.

4. **Verify installation:**

   ```powershell
   python -m queuectl.cli --help
   ```

---

## 💻 Usage Examples

> ⚠️ PowerShell has quoting issues when passing JSON.
> Use the provided helper scripts (`enqueue_job.py` or `enqueue.ps1`) instead of raw JSON commands.

---

### 🟢 Enqueue a Job

#### Option 1: Using the helper script (recommended)

```powershell
# Auto-generate job ID
python enqueue_job.py - "echo hello" 2

# Or specify job ID
python enqueue_job.py job2 "echo second job" 3
```

#### Option 2: Using PowerShell helper alias

```powershell
.\enqueue.ps1 job3 "python -c `"print('hi')`"" 2
```

**Parameters:**

```
Usage: python enqueue_job.py <job_id_or_-> <command> [max_retries]
Use '-' for auto-generated ID.
```

---

### 📋 List All Jobs

```powershell
python -m queuectl.cli list
```

---

### 📊 View Queue Status

```powershell
python -m queuectl.cli status
```

**Example Output:**

```json
{
  "pending": 1,
  "processing": 0,
  "completed": 2,
  "failed": 0,
  "dead": 0
}
```

---

### ⚙️ Start Worker(s)

```powershell
# Start one worker
python -m queuectl.cli worker --count 1

# Start three workers
python -m queuectl.cli worker --count 3
```

**Example Output:**

```
Starting 1 worker(s)...
[Worker-1] started
[Worker-1] Executing job 1234: echo hello
hello
[Worker-1] completed job successfully
```

Workers gracefully shut down on `Ctrl + C`.

---

### ☠️ Dead Letter Queue (DLQ)

When a job fails after all retries, it’s moved to the **DLQ**.

```powershell
# List DLQ
python -m queuectl.cli dlq list

# Retry a DLQ job
python -m queuectl.cli dlq retry <job-id>
```

---

### ⚙️ Configuration

QueueCTL stores configurable parameters (like backoff base) in a small config table.

```powershell
# Set exponential backoff base
python -m queuectl.cli config set backoff_base 3

# Get configuration value
python -m queuectl.cli config get backoff_base
```

---

## 🔄 Job Lifecycle

| State        | Description                         |
| ------------ | ----------------------------------- |
| `pending`    | Waiting to be picked up by a worker |
| `processing` | Currently executing                 |
| `completed`  | Successfully executed               |
| `failed`     | Failed but retryable                |
| `dead`       | Permanently failed (moved to DLQ)   |

---

## 🧮 Retry & Backoff Logic

When a job fails, it retries automatically after:

```
delay = base ** attempts
```

(Default base = 2)
After exceeding `max_retries`, it moves to DLQ.

---

## 🧱 Persistence

* All job data is stored in **SQLite (`queuectl.db`)**
* Data survives restarts — no jobs are lost between sessions

---

## 🥪 Testing Scenarios

### ✅ 1. Successful job

```powershell
python enqueue_job.py ok1 "echo hello" 2
python -m queuectl.cli worker --count 1
```

### ✅ 2. Failing job (to test retries + DLQ)

```powershell
.\enqueue.ps1 fail1 "python -c `"import sys; exit(1)`"" 2
python -m queuectl.cli worker --count 1
python -m queuectl.cli dlq list
```

### ✅ 3. Multiple workers in parallel

```powershell
python enqueue_job.py long1 "python -c \"import time; time.sleep(3); print('done1')\"" 1
python enqueue_job.py long2 "python -c \"import time; time.sleep(3); print('done2')\"" 1
python -m queuectl.cli worker --count 2
```

---

## ⚙️ Architecture Summary

| Component        | Role                                             |
| ---------------- | ------------------------------------------------ |
| `cli.py`         | CLI interface, argument parsing, command routing |
| `models.py`      | SQLite persistence, CRUD operations for jobs     |
| `worker.py`      | Executes pending jobs, handles retries and DLQ   |
| `enqueue_job.py` | Helper script to enqueue jobs safely             |
| `enqueue.ps1`    | PowerShell-friendly enqueue wrapper              |

**Execution flow:**

1. Enqueue job → saved to `queuectl.db`
2. Worker polls DB for `pending` jobs
3. Executes `command` (via subprocess)
4. Updates state (`completed` / `failed`)
5. Retries failed jobs with exponential backoff
6. After max retries → moved to DLQ

---

## 💡 Assumptions & Trade-offs

* SQLite chosen for simplicity and persistence
* Workers are **threads**, not OS-level processes
* No per-job timeout yet (can be added easily)
* No dashboard — pure CLI-based system

---

## 🔧 Future Improvements

* Job timeout & cancellation
* Job priority levels
* Job scheduling (`run_at` future time)
* Store command output logs
* Add a lightweight web dashboard for monitoring

---

## 📦 Submission Checklist

✅ Core features (enqueue, worker, retry, DLQ)
✅ Persistent job storage
✅ Multiple worker threads
✅ CLI interface
✅ Config management
✅ Clean, modular code
✅ Ready-to-run demo

---

## 🏁 Author

**Sanjeev B**
**BL.EN.U4ECE22211 AMRITA BANGALORE ECE BRANCH 2026**
**Github: Sanjeev0506**
Backend Developer Internship Assignment — QueueCTL
Python-based CLI Job Queue System (2025)
