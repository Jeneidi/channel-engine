"""POSIX daily runner. Status line one is the outcome, the rest are checkpoints."""
import fcntl
import signal
import time


class UsageLimit(Exception):
    """Retry on the next invocation."""


def run(root, channels, work, cap=14400):
    root.mkdir(parents=True, exist_ok=True)
    status = root / "status"
    with (root / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        done = []
        if status.exists() and time.time() - status.stat().st_mtime < 1200 * 60:
            state, *notes = status.read_text().splitlines()
            if state == "partial":  # expire after 20 hours to avoid carrying into tomorrow
                done = notes

        def save(state):
            temp = root / "status.new"
            temp.write_text("\n".join([state, *done]) + "\n")
            temp.replace(status)
            return state

        def timeout(*_):
            raise TimeoutError("wall clock limit")

        if cap <= 0:
            return save("timeout")
        # ponytail: one local process, no provider polling. SIGALRM interrupts
        # work mid-channel. subprocess.run also kills its child on interruption.
        previous = signal.signal(signal.SIGALRM, timeout)
        deadline = time.monotonic() + cap
        try:
            signal.setitimer(signal.ITIMER_REAL, cap)
            save("running")
            for channel in channels:
                if channel not in done:
                    work(channel)
                    done.append(channel)
                    save("running")
            return save("done" if time.monotonic() < deadline else "timeout")
        except UsageLimit:
            return save("partial")
        except TimeoutError:
            return save("timeout")
        except Exception:
            save("failed")
            raise
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
