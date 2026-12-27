"""Private, opt-in Inkling disk checkpoints on a mounted volume."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import shutil


def check_restore(env):
    # A restart with this combination faulted on gfx1201. Cause unconfirmed.
    if (env.get('INK_CACHE_MOUNT') or env.get('IE_DISK_CACHE')) and env.get('IE_KV_H2D_PIPE') == '0':
        raise ValueError('Disk restore with IE_KV_H2D_PIPE=0 is blocked after a GPU fault; disable disk checkpoints')


def acquire(mount, spec, gb='64'):
    mount = Path(mount).resolve(strict=True)
    if not mount.is_mount() or mount == Path('/'):
        raise ValueError('INK_CACHE_MOUNT must be a mounted data volume')
    if not re.fullmatch('[0-9a-z:.]{1,128}', spec) or not str(gb).isdigit() or not 1 <= int(gb) <= 256:
        raise ValueError('Invalid profile or INK_CACHE_GB (1–256 decimal GB per profile)')
    directory = mount / f'.foundry-ink-{os.getuid()}-{spec}'
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if directory.is_symlink() or not directory.is_dir() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Cache must be a private directory owned by this user')
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise
    return fd, dict(IE_DISK_CACHE=str(directory), IE_DISK_CACHE_GB=str(int(gb)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mount')
    parser.add_argument('spec')
    parser.add_argument('--purge', action='store_true')
    args = parser.parse_args()
    fd, settings = acquire(args.mount, args.spec)
    directory = Path(settings['IE_DISK_CACHE'])
    print(directory)
    if args.purge:
        shutil.rmtree(directory)
    os.close(fd)
