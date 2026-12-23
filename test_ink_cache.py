import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from ink_cache import acquire


class CacheTests(TestCase):
    def test_missing_mount(self):
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            acquire(tmp,'32:5')

    @mock.patch.object(Path,'is_mount',return_value=True)
    def test_private_exclusive_profiles(self,_):
        with TemporaryDirectory() as tmp:
            fd, first = acquire(tmp,'32:5')
            try:
                with self.assertRaises(BlockingIOError): acquire(tmp,'32:5')
                other, second = acquire(tmp,'96:5')
                os.close(other)
                self.assertNotEqual(first['IE_DISK_CACHE'],second['IE_DISK_CACHE'])
                self.assertEqual(Path(first['IE_DISK_CACHE']).stat().st_mode & 0o777,0o700)
            finally: os.close(fd)
            again,_ = acquire(tmp,'32:5')
            os.close(again)

    @mock.patch.object(Path,'is_mount',return_value=True)
    def test_invalid_settings_and_links(self,_):
        with TemporaryDirectory() as tmp:
            for spec,gb in [('a/b','64'),('32','0'),('32','257')]:
                with self.assertRaises(ValueError): acquire(tmp,spec,gb)
            link=Path(tmp)/f'.foundry-ink-{os.getuid()}-32'
            link.symlink_to(tmp)
            with self.assertRaises(ValueError): acquire(tmp,'32')
