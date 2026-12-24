"""Exercise the release gate with real packages but no uploads."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import release

folder = Path(sys.argv[1])
version = sys.argv[2]
commit = release.git("rev-parse", "HEAD")
rebuilt = folder.parent / "preview"
candidate = release.preview() if version == release.BASE else version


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
        with patch.object(release, "preview", return_value=candidate), \
                patch.object(release, "existing") as lookup:
            def existing(name, v):
                if v != version:
                    return rebuilt / f"{name}.{v}.nupkg"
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
                if v != version:
                    return rebuilt / f"{name}.{v}.nupkg"
                file = folder / f"{name}.{v}.nupkg"
                return other if file == path else file

            with patch.object(release, "preview", return_value=candidate), \
                    patch.object(release, "existing", side_effect=lookup), \
                    self.assertRaisesRegex(ValueError, "differs"):
                release.pending(folder, version, commit, True)

    @unittest.skipUnless(version == release.BASE, "requires stable and preview builds")
    def test_promotion_checks_entire_preview_before_push(self):
        # Change the last package so any premature pushes are observable.
        last = "Zigrok.MonoGame.Framework.WindowsDX"
        source = rebuilt / f"{last}.{candidate}.nupkg"
        for change in (None, ".dll", ".targets"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                signed = Path(tmp) / source.name
                with ZipFile(source) as src, ZipFile(signed, "w") as dest:
                    for name in src.namelist():
                        data = src.read(name)
                        dest.writestr(name, b"changed" if change and name.endswith(change) else data)
                    dest.writestr(".signature.p7s", b"simulated repository signature")

                def lookup(name, v):
                    if v == release.BASE:
                        return None
                    return signed if name == last else rebuilt / f"{name}.{v}.nupkg"

                with patch.object(release, "preview", return_value=candidate), \
                        patch.object(release, "existing", side_effect=lookup), \
                        patch.dict(os.environ, NUGET_API_KEY="unused"), \
                        patch.object(release.subprocess, "run") as push:
                    if change:
                        with self.assertRaisesRegex(ValueError, "preview .* differs"):
                            release.publish(folder, version, commit)
                        push.assert_not_called()
                    else:
                        release.publish(folder, version, commit)
                        self.assertEqual(push.call_count, 4)

    def test_stable_requires_preview(self):
        if version == release.BASE:
            with patch.object(release, "preview", return_value=version + "-preview.1"), \
                    patch.object(release, "existing", return_value=None), \
                    self.assertRaisesRegex(ValueError, "matching preview"):
                release.pending(folder, version, commit, True)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
