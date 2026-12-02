"""Small file-system helpers for safe, private, durable writes."""
import os


def fsync_dir(path):
    """fsync the directory holding `path`, so a rename into it survives a
    power loss. POSIX only; quietly does nothing where unsupported."""
    if not hasattr(os, "O_DIRECTORY"):
        return
    try:
        fd = os.open(os.path.dirname(os.path.abspath(path)) or ".", os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def private_dir(path):
    """Create `path` as 0700, or take group/world access away from an
    existing one."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        st = os.stat(path)
        if st.st_mode & 0o077:
            os.chmod(path, st.st_mode & 0o700)
    except OSError:
        pass


def write_private(path, data):
    """Atomically replace `path` with `data` (bytes), readable only by the
    owner from the moment it exists, fsynced, rename made durable."""
    tmp = path + ".tmp"
    try:
        os.unlink(tmp)  # never write through a leftover file or link
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(path)
