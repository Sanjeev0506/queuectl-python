# queuectl/cli.py
import argparse
import json
import sys
from queuectl import models
from queuectl import worker

# --- Command Handlers ---

def cmd_enqueue(args):
    try:
        job_data = json.loads(args.job_json)
        models.insert_job(job_data)
        print(f"Enqueued job {job_data['id']}")
    except json.JSONDecodeError:
        print("Invalid JSON payload")
    except Exception as e:
        print(f"Error enqueueing job: {e}")

def cmd_list(args):
    jobs = models.list_jobs(args.state)
    if not jobs:
        print("No jobs found.")
        return
    for j in jobs:
        print(json.dumps(j, indent=2))

def cmd_status(args):
    stats = models.job_stats()
    print(json.dumps(stats, indent=2))

def cmd_worker(args):
    count = args.count or 1
    print(f"Starting {count} worker(s)...")
    worker.start_workers(count)

def cmd_dlq(args):
    if args.action == "list":
        dlq_jobs = models.list_dlq()
        if not dlq_jobs:
            print("DLQ is empty.")
            return
        for j in dlq_jobs:
            print(json.dumps(j, indent=2))
    elif args.action == "retry":
        job_id = args.job_id
        if not job_id:
            print("Please specify a job id to retry.")
            return
        ok = models.retry_dlq_job(job_id)
        if ok:
            print(f"Retried job {job_id} from DLQ.")
        else:
            print(f"Job {job_id} not found in DLQ.")

def cmd_config(args):
    if args.subcmd == "set":
        models.set_config(args.key, args.value)
        print(f"Config {args.key} set to {args.value}")
    elif args.subcmd == "get":
        val = models.get_config(args.key)
        if val is None:
            print(f"Config {args.key} not found.")
        else:
            print(f"{args.key} = {val}")

# --- CLI Setup ---

def main(argv=None):
    parser = argparse.ArgumentParser(prog="queuectl", description="QueueCTL Job Queue CLI")
    sub = parser.add_subparsers(dest="cmd")

    # enqueue
    p_enq = sub.add_parser("enqueue", help="Enqueue a new job")
    p_enq.add_argument("job_json", help="Job JSON string")
    p_enq.set_defaults(func=cmd_enqueue)

    # list
    p_list = sub.add_parser("list", help="List jobs")
    p_list.add_argument("--state", help="Filter by job state", required=False)
    p_list.set_defaults(func=cmd_list)

    # status
    p_status = sub.add_parser("status", help="Show job statistics")
    p_status.set_defaults(func=cmd_status)

    # worker
    p_worker = sub.add_parser("worker", help="Run workers")
    p_worker.add_argument("--count", type=int, default=1, help="Number of workers to run")
    p_worker.set_defaults(func=cmd_worker)

    # dlq
    p_dlq = sub.add_parser("dlq", help="Dead Letter Queue operations")
    p_dlq_sub = p_dlq.add_subparsers(dest="action")
    p_dlq_list = p_dlq_sub.add_parser("list", help="List DLQ jobs")
    p_dlq_list.set_defaults(func=cmd_dlq)
    p_dlq_retry = p_dlq_sub.add_parser("retry", help="Retry a DLQ job")
    p_dlq_retry.add_argument("job_id", help="Job ID to retry")
    p_dlq_retry.set_defaults(func=cmd_dlq)

    # config
    p_conf = sub.add_parser("config", help="Configuration commands")
    p_conf_sub = p_conf.add_subparsers(dest="subcmd")
    p_conf_set = p_conf_sub.add_parser("set", help="Set a configuration value")
    p_conf_set.add_argument("key")
    p_conf_set.add_argument("value")
    p_conf_set.set_defaults(func=cmd_config)
    p_conf_get = p_conf_sub.add_parser("get", help="Get a configuration value")
    p_conf_get.add_argument("key")
    p_conf_get.set_defaults(func=cmd_config)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 1
    return args.func(args)

if __name__ == "__main__":
    main()
