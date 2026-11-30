from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("hold", "try"))
    parser.add_argument("module_root", type=Path)
    arguments = parser.parse_args()
    sys.path.insert(0, str(arguments.module_root))

    from xaa.runtime.docker_resource_budget import docker_container_creation_lock

    if arguments.mode == "hold":
        async with docker_container_creation_lock(deadline=time.monotonic() + 10):
            print("ACQUIRED", flush=True)
            await asyncio.to_thread(sys.stdin.readline)
            print("RELEASED", flush=True)
        return 0

    try:
        async with docker_container_creation_lock(deadline=time.monotonic() + 1):
            print("ACQUIRED", flush=True)
    except TimeoutError:
        print("TIMED_OUT", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
