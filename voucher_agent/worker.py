"""JSON lines. Accept a batch or a single question for legacy callers."""

import json
import sys

from planner import LocalPlanner

if __name__ == "__main__":
    model = LocalPlanner(sys.argv[1])
    for line in sys.stdin:
        data = json.loads(line)
        batch = data if isinstance(data, list) else [data]
        output = model.batch(batch)
        print(json.dumps(output if isinstance(data, list) else output[0]), flush=True)
