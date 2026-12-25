"""Offline negative tests. These fixtures are never passed to a native loader."""
from hashlib import sha256
import io
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import build
import package as p


def linux(sdl):
    header = b"\x7fELF\x02\x01" + bytes(10) + struct.pack("<HH", 3, 62)
    exports = b"MGP_Platform_GetGraphicsBackend\0MGP_Platform_GetSdlVersion\0MGG_GraphicsDevice_Create\0"
    return header + exports + b"MGG_Vulkan.cpp" + (b"SDL_LEGACY_VERSION" if sdl == 2 else b"")


class GateTests(unittest.TestCase):
    def test_windows_dependencies_use_installed_visual_studio(self):
        with TemporaryDirectory() as root, patch.object(build, "ENGINE", Path(root)), \
                patch.object(build, "SYSTEM", "win"), patch.object(build, "run") as run:
            for arch in ("x64", "arm64"):
                run.reset_mock()
                build.dependencies(3, arch)
                configure = [c.args for c in run.call_args_list if c.args[:2] == ("cmake", "-S")]
                self.assertEqual(len(configure), 2)
                for args in configure:
                    self.assertNotIn("-G", args)
                    self.assertEqual(args[args.index("-A") + 1], arch)
                    self.assertEqual(args[args.index("-T") + 1], "v143")

    def test_expected_matrix(self):
        self.assertEqual(len(p.IDS), 5)
        self.assertEqual({k: len(list(p.libraries(k))) for k in p.BACKENDS},
                         {"Vulkan": 10, "Metal": 2, "DX12": 4, "Headless": 5})

    def test_reject_wrong_arch_backend_and_variant(self):
        p.check_binary(linux(3), "linux-x64", "Vulkan", 3)
        for rid, backend, sdl in (("linux-arm64", "Vulkan", 3), ("linux-x64", "Vulkan", 2),
                                  ("linux-x64", "Headless", 3), ("osx", "Vulkan", 3)):
            with self.subTest(rid=rid, backend=backend, sdl=sdl), self.assertRaises(ValueError):
                p.check_binary(linux(3), rid, backend, sdl)

    def test_headless_elf_uses_exported_backend_not_adapter_text(self):
        for machine, rid, code in [
            (62, "linux-x64", "f3 0f 1e fa b8 06 00 00 00 c3"),
            (183, "linux-arm64", "5f 24 03 d5 c0 00 80 52 c0 03 5f d6"),
        ]:
            with self.subTest(rid=rid):
                # Minimal ELF sections for dynamic symbols, string table and executable code.
                data = bytearray(512)
                data[:6] = b"\x7fELF\x02\x01"
                struct.pack_into("<HH", data, 16, 3, machine)
                struct.pack_into("<Q", data, 40, 64)
                struct.pack_into("<HH", data, 58, 64, 4)
                struct.pack_into("<IIQQQQIIQQ", data, 128, 0, 11, 0, 0, 320, 24, 2, 0, 8, 24)
                struct.pack_into("<IIQQQQ", data, 192, 0, 3, 0, 0, 344, 140)
                struct.pack_into("<IIQQQQ", data, 256, 0, 1, 6, 4096, 496, 16)
                body = bytes.fromhex(code)
                struct.pack_into("<IBBHQQ", data, 320, 1, 0x12, 0, 3, 4096, len(body))
                names = b"MGP_Platform_GetGraphicsBackend\0MGP_Platform_GetSdlVersion\0MGG_GraphicsDevice_Create\0"
                data[345:345 + len(names)] = names
                data[496:496 + len(body)] = body
                data.extend(b"MonoGame HeadlesHeadless Adapter")
                p.check_binary(data, rid, "Headless", 3)
                data[501] ^= 1
                data.extend(b"MonoGame Headless Adapter")
                with self.assertRaisesRegex(ValueError, "Expected Headless"):
                    p.check_binary(data, rid, "Headless", 3)

    def test_reject_missing_runtime_before_pack(self):
        with TemporaryDirectory() as directory, patch.object(p, "common", return_value={}), \
                patch.object(p.subprocess, "run") as run:
            with self.assertRaises(FileNotFoundError):
                p.pack_runtime("Metal", Path(directory), Path(directory), "a" * 40)
            run.assert_not_called()

    def test_embedded_notice_pin(self):
        with TemporaryDirectory() as directory, patch.object(p.sdl_notices, "COMMON", {}), \
                patch.object(p.sdl_notices, "EXTRA", {3: {"file.c": (2, 3)}}):
            root = Path(directory)
            expected = b"SDL3 / file.c\n\n/* notice\npermission */\n"
            with patch.dict(p.sdl_notices.DIGESTS, {3: sha256(expected).hexdigest()}):
                source = root / "file.c"
                source.write_bytes(b"code\n/* notice\npermission */\ncode\n")
                self.assertEqual(p.sdl_notices.collect(root, 3), expected)
                source.write_bytes(b"code\n/* notice */\ncode\n")
                with self.assertRaisesRegex(ValueError, "embedded SDL3"):
                    p.sdl_notices.collect(root, 3)

    def test_release_batch(self):
        package = p.PREFIX + "Vulkan"
        commit = "a" * 40
        notice = "licenses/SDL3-dependencies.txt"
        assets = {"LICENSE.txt": b"license", notice: b"embedded"}

        def fixture(change=None, signature=False):
            data = io.BytesIO()
            entries = {name: b"standard" for name in p.STANDARD}
            entries.update(assets)
            entries[package + ".nuspec"] = f"""<package><metadata>
                <id>{package}</id><version>{p.VERSION}</version>
                <authors>MonoGame Team,Zigrok</authors><license type="expression">MS-PL</license>
                <readme>PACKAGE.md</readme><repository type="git" url="{p.release.REPO}" commit="{commit}"/>
                <dependencies><group targetFramework=".NETStandard2.1">
                  <dependency id="{p.NATIVE}" version="[{p.VERSION}]"/>
                </group></dependencies></metadata></package>""".encode()
            for _, sdl, name in p.libraries("Vulkan"):
                entries["buildTransitive/native/" + name] = linux(sdl)
            if signature:
                entries[".signature.p7s"] = b"repository"
            if change:
                change(entries)
            with ZipFile(data, "w") as bundle:
                for name, content in entries.items():
                    bundle.writestr(name, content)
            return data.getvalue()

        with TemporaryDirectory() as directory, patch.object(p, "IDS", [package]), \
                patch.dict(p.BACKENDS, {"Vulkan": ("linux-x64",)}), \
                patch.object(p, "common", return_value=assets), \
                patch.object(p.release, "existing") as existing:
            root = Path(directory)
            path = root / p.filename(package)
            path.write_bytes(fixture())
            p.verify(root, commit, "stage")
            manifest = root / "SHA256SUMS"
            digest = sha256(manifest.read_bytes()).hexdigest()
            existing.return_value = None
            self.assertEqual(p.verify(root, commit, "publish", digest), [path])
            existing.return_value = io.BytesIO(fixture(signature=True))
            self.assertEqual(p.verify(root, commit, "publish", digest), [])
            existing.return_value = io.BytesIO(fixture(lambda files: files.update({"_rels/.rels": b"different"})))
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                p.verify(root, commit, "publish", digest)
            for change in (lambda files: files.update({"LICENSE.txt": b"changed"}),
                           lambda files: files.update({notice: b"changed"}),
                           lambda files: files.update({"extra.dll": b"unexpected"}),
                           lambda files: files.update({"license.txt": b"duplicate"}),
                           lambda files: files.update({package + ".nuspec": files[package + ".nuspec"].replace(
                               b"[" + p.VERSION.encode() + b"]", p.VERSION.encode())})):
                with self.assertRaises(ValueError):
                    p.payload(io.BytesIO(fixture(change)), package, commit)
            with self.assertRaisesRegex(ValueError, "metadata"):
                p.verify(root, "b" * 40, "check", digest)
            with self.assertRaisesRegex(ValueError, "digest"):
                p.verify(root, commit, "check", "0" * 64)
            manifest.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "manifest"):
                p.verify(root, commit, "check", digest)
            (root / "other.nupkg").touch()
            with self.assertRaisesRegex(ValueError, "inventory"):
                p.verify(root, commit, "check", digest)


if __name__ == "__main__":
    unittest.main()
