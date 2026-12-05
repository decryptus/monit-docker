"""Private subprocess entry point; no shell, commands, mutations or disk scans."""
import json
import sys
from monit_docker.adapters.storage import collect_storage, MAX_WORKER_INPUT, MAX_WORKER_OUTPUT


def main():
    payload = sys.stdin.buffer.read(MAX_WORKER_INPUT + 1)
    if len(payload) > MAX_WORKER_INPUT:
        return 1
    try:
        result = collect_storage(**json.loads(payload))
        output = json.dumps(result, allow_nan=False).encode()
        if len(output) > MAX_WORKER_OUTPUT:
            return 1
        sys.stdout.buffer.write(output)
        return 0
    except Exception:
        return 1


if __name__ == '__main__':
    sys.exit(main())
