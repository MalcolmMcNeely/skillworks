import threading
from pathlib import Path

from filelock import FileLock, Timeout

from sidecar.locator import SUFFIX, main_checkout_of

LOCK = ".skillworks-lock"
WAIT_SECONDS = 1
EXCLUDE = Path(".git") / "info" / "exclude"


# A Sidecar a person made a git repo holds the lock beside their Steering, and a commit of it must never carry the lock.
def exclude_lock(folder):
    if not (folder / ".git").is_dir():
        return
    exclude = folder / EXCLUDE
    line = "/" + LOCK
    held = exclude.read_text(encoding="utf-8") if exclude.is_file() else ""
    if line in held.splitlines():
        return
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with exclude.open("a", encoding="utf-8", newline="\n") as kept:
        kept.write(("" if not held or held.endswith("\n") else "\n") + line + "\n")


class Sidecar:
    def __init__(self, folder, main, clock):
        self.folder = Path(folder)
        self.main = main
        self.clock = clock
        # Not held per thread, because the beat that takes it runs on a thread of its own.
        self.lock = FileLock(self.folder / LOCK, thread_local=False)

    @staticmethod
    def of(runner, where, clock):
        main = main_checkout_of(runner, where)
        return Sidecar(main.with_name(main.name + SUFFIX), main, clock)

    # Runs no git, so the Sidecar's git, when a person made one, holds only the Steering they commit by hand.
    def write(self, change):
        self.folder.mkdir(parents=True, exist_ok=True)
        exclude_lock(self.folder)
        self.take()
        try:
            change(self.folder)
        finally:
            self.lock.release()

    # Under the write's lock, so a read never sees half of a write. A Sidecar not yet made holds nothing.
    def read(self, look, otherwise=None):
        if not self.folder.is_dir():
            return otherwise
        exclude_lock(self.folder)
        self.take()
        try:
            return look(self.folder)
        finally:
            self.lock.release()

    # The wait is on the Clock, so a test holds time still while a second writer waits its turn.
    def take(self):
        try:
            self.lock.acquire(blocking=False)
            return
        except Timeout:
            pass
        taken = threading.Event()

        def again():
            if taken.is_set():
                return
            try:
                self.lock.acquire(blocking=False)
                taken.set()
            except Timeout:
                pass

        stop = self.clock.every(WAIT_SECONDS, again)
        taken.wait()
        stop()
