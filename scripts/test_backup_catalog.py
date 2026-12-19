import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backup_catalog import backup, check_direct_host, check_output_directory, REPO_ROOT, sha256_file


class BackupTests(unittest.TestCase):
    def test_rejects_repo_directory_and_pooled_host(self):
        with self.assertRaises(ValueError):
            check_output_directory(REPO_ROOT)
        for host in ("ep-example-pooler.neon.tech", "postgresql://user:password@ep-example.neon.tech/db",
                     "example.com", "ep-example.neon.tech:5432"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                check_direct_host(host)

    def test_rejects_connection_string_as_database(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            backup("ep-example.neon.tech", "postgresql://foo:secret@ep-example.neon.tech/db", "owner", directory)

    @patch("backup_catalog.shutil.which", return_value="/usr/bin/pg-tool")
    @patch.dict(os.environ, {"PGPASSWORD": "must-not-be-passed", "PGSERVICE": "unexpected"}, clear=False)
    def test_creates_archive_checksum_and_does_not_pass_secrets_to_subprocess(self, _which):
        def fake_run(args, **kwargs):
            self.assertNotIn("PGPASSWORD", kwargs["env"])
            self.assertNotIn("PGSERVICE", kwargs["env"])
            self.assertEqual(kwargs["env"]["PGCHANNELBINDING"], "require")
            if args[0] == "pg_dump":
                self.assertIn("--password", args)
                Path(args[args.index("--file") + 1]).write_bytes(b"test archive")
            else:
                self.assertEqual(args[:2], ["pg_restore", "--list"])
        with tempfile.TemporaryDirectory() as directory, patch("backup_catalog.subprocess.run", side_effect=fake_run):
            archive, checksum = backup("ep-example.neon.tech", "neondb", "owner", directory)
            self.assertEqual(checksum.read_text().split()[0], sha256_file(archive))
            self.assertEqual(len(list(Path(directory).iterdir())), 2)

    @patch("backup_catalog.shutil.which", return_value="/usr/bin/pg-tool")
    def test_failed_dump_leaves_no_partial_file(self, _which):
        with tempfile.TemporaryDirectory() as directory, patch(
            "backup_catalog.subprocess.run", side_effect=subprocess.CalledProcessError(1, "pg_dump")
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                backup("ep-example.neon.tech", "neondb", "owner", directory)
            self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
