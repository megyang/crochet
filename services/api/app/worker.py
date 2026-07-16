"""Worker process entrypoint.

The MVP executes jobs synchronously. This explicit process boundary lets Docker Compose and a
future Redis consumer keep a stable command while persistence is introduced.
"""

import signal
import threading


def main() -> None:
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    print("Crochet worker ready; synchronous MVP has no queued jobs.", flush=True)
    stop.wait()


if __name__ == "__main__":
    main()
