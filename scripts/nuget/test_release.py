"""Exercise the release gate with real packages but no uploads."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import release

folder = Path(sys.argv[1])
version = sys.argv[2]
commit = release.git("rev-parse", "HEAD")


class ReleaseTests(unittest.TestCase):
    def test_number_is_tied_to_merge(self):
        for history, expected in [("a", 1), ("c\nb\na", 3)]:
            with patch.object(release, "git", side_effect=[history, "a"]):
                self.assertEqual(release.preview(), f"{release.BASE}-preview.{expected}")

    def test_bad_version_or_commit(self):
        for bad, sha in [(version, "wrong"), ("1.0.0", commit)]:
            with self.assertRaises(ValueError):
                release.pending(folder, bad, sha, False)

    def test_unlisted_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in folder.iterdir():
                (Path(tmp) / path.name).touch()
            (Path(tmp) / "extra.nupkg").touch()
            with self.assertRaisesRegex(ValueError, "package set"):
                release.pending(Path(tmp), version, commit, False)

    def test_retry(self):
        files = release.pending(folder, version, commit, False)
        self.assertEqual(len(files), 4)
        with patch.object(release, "preview", return_value=version), \
                patch.object(release, "existing") as lookup:
            def existing(name, v):
                path = folder / f"{name}.{v}.nupkg"
                return path if path != files[-1] or v == release.BASE else None

            lookup.side_effect = existing
            if version == release.BASE:
                self.assertEqual(release.pending(folder, version, commit, True), [])
            else:
                self.assertEqual(release.pending(folder, version, commit, True), files[-1:])

    def test_conflicting_payload(self):
        path = next(folder.iterdir())
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / path.name
            with ZipFile(path) as source, ZipFile(other, "w") as dest:
                for name in source.namelist():
                    dest.writestr(name, b"changed" if name.endswith(".dll") else source.read(name))
            def lookup(name, v):
                file = folder / f"{name}.{v}.nupkg"
                return other if file == path else file

            with patch.object(release, "preview", return_value=version), \
                    patch.object(release, "existing", side_effect=lookup), \
                    self.assertRaisesRegex(ValueError, "differs"):
                release.pending(folder, version, commit, True)

    def test_stable_requires_preview(self):
        if version == release.BASE:
            with patch.object(release, "preview", return_value=version + "-preview.1"), \
                    patch.object(release, "existing", return_value=None), \
                    self.assertRaisesRegex(ValueError, "matching preview"):
                release.pending(folder, version, commit, True)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
