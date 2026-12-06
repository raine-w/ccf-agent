from .config import ResearchError


class WorkspaceLock:
    """Prevent two Web servers from processing the same workspace queue."""
    def __init__(self, path):
        self.stream = path.open("a+b")
        if path.stat().st_size == 0:
            self.stream.write(b"0")
            self.stream.flush()
        self.stream.seek(0)
        try:
            import os
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.stream.close()
            raise ResearchError("该工作目录已有运行中的 ccf-agent，请使用现有页面或另选工作目录。") from exc

    def close(self):
        self.stream.close()
