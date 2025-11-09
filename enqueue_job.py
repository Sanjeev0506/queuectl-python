# enqueue_job.py
import sys, uuid
from queuectl import cli

def main():
    if len(sys.argv) < 3:
        print("Usage: python enqueue_job.py <job_id_or_-> <command> [max_retries]")
        print("Use '-' for job_id to auto-generate.")
        sys.exit(1)
    jid = sys.argv[1]
    if jid == "-":
        jid = str(uuid.uuid4())
    cmd = sys.argv[2]
    max_retries = int(sys.argv[3]) if len(sys.argv) >=4 else 3
    payload = f'{{"id":"{jid}","command":"{cmd}","max_retries":{max_retries}}}'
    cli.main(["enqueue", payload])

if __name__ == "__main__":
    main()
