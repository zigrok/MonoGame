"""Pack the platform companions and verify the complete, frozen release before any writes."""
import hashlib
import io
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import sdl_notices

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "nuget"))
import release

VERSION = "3.8.5-preview.1"
NATIVE = "Zigrok.MonoGame.Framework.Native"
IOS = "Zigrok.MonoGame.Framework.iOS"
PREFIX = "Zigrok.MonoGame.Runtime."
RIDS = ("win-x64", "win-arm64", "linux-x64", "linux-arm64", "osx")
BACKENDS = {"Vulkan": RIDS, "DX12": RIDS[:2], "Metal": ("osx",), "Headless": RIDS}
IDS = [PREFIX + name for name in BACKENDS] + [IOS]
LIB = {"win": "mgruntime.dll", "linux": "libmgruntime.so", "osx": "libmgruntime.dylib"}
STANDARD = {"_rels/.rels", "[Content_Types].xml", "package/services/metadata/core-properties/nuget.psmdcp"}
FILES = {"Icon.png": "Images/Icon.png", "LICENSE.txt": "LICENSE.txt",
         "THIRD-PARTY-NOTICES.txt": "THIRD-PARTY-NOTICES.txt", "PACKAGE.md": "scripts/platforms/PACKAGE.md"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def libraries(backend):
    for rid in BACKENDS[backend]:
        for sdl in ([3] if backend == "Headless" else [2, 3]):
            yield rid, sdl, f"{rid}/sdl{sdl}/{LIB[rid.split('-')[0]]}"


def check_headless_elf(data, rid):
    # GCC may materialize the adapter name using overlapping vector loads.
    # Inspect the exported constant getter instead, even on a foreign host.
    # Pinned Linux Release builds use ELF64 little endian and may enable CET/BTI.
    table, = struct.unpack_from("<Q", data, 40)
    stride, count = struct.unpack_from("<HH", data, 58)
    require(stride == 64 and table + count * stride <= len(data), "Invalid ELF section table")
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, table + i * stride) for i in range(count)]
    for _, kind, _, _, offset, size, link, _, _, entry in sections:
        if kind != 11:  # SHT_DYNSYM
            continue
        require(entry == 24 and size % entry == 0 and offset + size <= len(data), "Invalid ELF exports")
        require(link < count and sections[link][1] == 3, "Invalid ELF string table")
        strings, span = sections[link][4:6]
        require(strings + span <= len(data), "Truncated ELF string table")
        for pos in range(offset, offset + size, entry):
            name, info, visibility, index, address, length = struct.unpack_from("<IBBHQQ", data, pos)
            if not data.startswith(b"MGP_Platform_GetGraphicsBackend\0", strings + name, strings + span):
                continue
            require(0 < index < count, "Invalid ELF export section")
            _, _, flags, base, start, extent, *_ = sections[index]
            require(info == 0x12 and visibility == 0 and flags & 4 and base <= address
                    and address + length <= base + extent and start + extent <= len(data),
                    "Expected exported graphics backend function")
            begin = start + address - base
            code = data[begin:begin + length]
            if rid == "linux-x64":
                # endbr64 (optional), mov eax, 6, ret
                valid = code.removeprefix(bytes.fromhex("f3 0f 1e fa")) == bytes.fromhex("b8 06 00 00 00 c3")
            else:
                # bti c (optional), mov w0, 6, ret
                valid = code.removeprefix(bytes.fromhex("5f 24 03 d5")) == bytes.fromhex("c0 00 80 52 c0 03 5f d6")
            require(valid, "Expected Headless graphics backend (6)")
            return
    raise ValueError("Missing ELF graphics backend export")


def check_binary(data, rid, backend, sdl):
    """Check the actual native format, architecture and expected ABI exports, even across hosts."""
    require(rid in BACKENDS[backend], "Invalid platform")
    if rid == "osx":
        require(data[:8] == bytes.fromhex("cafebabe00000002")
                and {struct.unpack_from(">I", data, i)[0] for i in (8, 28)} == {0x1000007, 0x100000c},
                "Expected universal Mach-O")
        for index in (8, 28):
            cpu, _, start, size = struct.unpack_from(">4I", data, index)
            require(start + size <= len(data) and struct.unpack_from("<II", data, start) == (0xfeedfacf, cpu)
                    and struct.unpack_from("<I", data, start + 12)[0] == 6, "Invalid Mach-O dylib slice")
            check_symbols(data[start:start + size], backend, sdl, rid)
        return
    if rid.startswith("win"):
        offset = struct.unpack_from("<I", data, 60)[0]
        require(data[:2] == b"MZ" and data[offset:offset+4] == b"PE\0\0"
                and struct.unpack_from("<H", data, offset+4)[0] == (0x8664 if rid == "win-x64" else 0xaa64)
                and struct.unpack_from("<H", data, offset+22)[0] & 0x2000, f"Not a {rid} DLL")
    elif rid.startswith("linux"):
        require(data[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", data, 16)
                == (3, 62 if rid == "linux-x64" else 183), f"Not a {rid} shared object")
    check_symbols(data, backend, sdl, rid)


def check_symbols(data, backend, sdl, rid):
    # Also check both slices of universal builds and cross-compiled Windows
    # binaries. Native-host jobs call the APIs to verify their return values.
    for name in (b"MGP_Platform_GetGraphicsBackend", b"MGP_Platform_GetSdlVersion", b"MGG_GraphicsDevice_Create"):
        require(name + b"\0" in data, f"Missing native export {name}")
    marker = {"Headless": b"MonoGame Headless Adapter", "Metal": b"MTLCopyAllDevices",
              "DX12": b"D3D12CreateDevice", "Vulkan": b"MGG_Vulkan.cpp"}[backend]
    if backend == "Headless" and rid.startswith("linux"):
        check_headless_elf(data, rid)
    else:
        require(marker in data, "Incorrect backend for " + backend)
    # The pinned SDL2 implementation of SDL_GetVersion always checks this hint.
    require((b"SDL_LEGACY_VERSION" in data) == (sdl == 2), "Incorrect SDL variant")


def notices(backend):
    ext = ROOT / "native/monogame/external"
    paths = {"SDL3.txt": ext / "sdl3/LICENSE.txt", "stb.txt": ROOT / "external/stb/LICENSE"}
    if backend != "Headless":
        paths["SDL2.txt"] = ext / "sdl2/sdl/LICENSE.txt"
    if backend != "DX12":
        paths["FAudio.txt"] = ext / "faudio/LICENSE"
    if backend in ("Metal", "Vulkan"):
        paths["SPIRV-Cross.txt"] = ext / "spirv-cross/LICENSE"
        paths["KhronosFreeUse.txt"] = ext / "spirv-cross/LICENSES/LicenseRef-KhronosFreeUse.txt"
    # SDL also embeds Khronos headers in the non-Vulkan builds.
    paths.update({"MIT.txt": ext / "vulkan-headers/LICENSES/MIT.txt",
                  "Apache-2.0.txt": ext / "vulkan-headers/LICENSES/Apache-2.0.txt"})
    if backend == "Vulkan":
        paths.update({"Volk.txt": ext / "volk/LICENSE.md", "VMA.txt": ext / "vma/LICENSE.txt",
                      "Vulkan-Headers.txt": ext / "vulkan-headers/LICENSE.md",
                      "MoltenVK.txt": HERE / "MoltenVK.txt"})
    files = {"licenses/" + name: path.read_bytes() for name, path in paths.items()}
    for version in (2, 3):
        name = f"SDL{version}"
        if name + ".txt" in paths:
            files[f"licenses/{name}-dependencies.txt"] = sdl_notices.collect(paths[name + ".txt"].parent, version)
    return files


def common(package):
    files = {name: (ROOT / path).read_bytes() for name, path in FILES.items()}
    if package == IOS:
        files["build/" + package + ".targets"] = (ROOT / "MonoGame.Framework/MonoGame.Framework.iOS.targets").read_bytes()
    else:
        backend = package.removeprefix(PREFIX)
        files.update(notices(backend))
        files["lib/netstandard2.1/_._"] = b""
        files["buildTransitive/" + package + ".targets"] = (
            (HERE / "Runtime.targets").read_text().replace("@BACKEND@", backend).replace("@VERSION@", VERSION).encode())
    return files


def filename(package):
    return f"{package}.{VERSION}.nupkg"


def pack_runtime(backend, stage, out, commit):
    package = PREFIX + backend
    files = common(package)
    for rid, sdl, name in libraries(backend):
        data = (stage / backend / name).read_bytes()
        check_binary(data, rid, backend, sdl)
        files["buildTransitive/native/" + name] = data

    with TemporaryDirectory() as scratch:
        folder = Path(scratch)
        for name, data in files.items():
            target = folder / "assets" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        spec = folder / f"{package}.nuspec"
        spec.write_text(f"""<package>
  <metadata>
    <id>{package}</id>
    <version>{VERSION}</version>
    <authors>MonoGame Team,Zigrok</authors>
    <license type="expression">MS-PL</license>
    <icon>Icon.png</icon>
    <readme>PACKAGE.md</readme>
    <projectUrl>{release.REPO}</projectUrl>
    <repository type="git" url="{release.REPO}" commit="{commit}"/>
    <description>Zigrok fork of MonoGame. Native {backend} runtime and matching framework.</description>
    <dependencies>
      <group targetFramework="netstandard2.1">
        <dependency id="{NATIVE}" version="[{VERSION}]"/>
      </group>
    </dependencies>
  </metadata>
  <files><file src="assets/**/*" target=""/></files>
</package>""")
        subprocess.run(["dotnet", "pack", str(spec), "-o", str(out), "-p:ContinuousIntegrationBuild=true"], check=True)


def payload(source, package, commit):
    with ZipFile(source) as archive:
        names = archive.namelist()
        require(len(names) == len(set(n.casefold() for n in names)), "Duplicate entry")
        files = {n: archive.read(n) for n in names if n != ".signature.p7s"}
    spec = package + ".nuspec"
    meta = ET.fromstring(files[spec]).find("{*}metadata")
    repo = meta.find("{*}repository")
    require(meta.findtext("{*}id") == package and meta.findtext("{*}version") == VERSION
            and repo.get("url") == release.REPO and repo.get("commit") == commit
            and repo.get("type") == "git" and meta.findtext("{*}authors") == "MonoGame Team,Zigrok"
            and meta.findtext("{*}license") == "MS-PL" and meta.findtext("{*}readme") == "PACKAGE.md",
            "Unexpected metadata for " + package)
    groups = [g.get("targetFramework") for g in meta.iterfind("{*}dependencies/{*}group")]
    tfm = "net10.0-ios26.0" if package == IOS else ".NETStandard2.1"
    require(groups == [tfm], "Unexpected target framework for " + package)
    deps = [(d.get("id"), d.get("version")) for d in meta.iterfind(".//{*}dependency")]
    require(deps == ([("MonoGame.Library.OpenAL", "[1.24.3.2]")] if package == IOS
                     else [(NATIVE, f"[{VERSION}]")]), f"Unexpected dependencies {deps}")
    fixed = common(package)
    for name, data in fixed.items():
        require(files[name] == data and (data or name.endswith("/_._")), "Incorrect asset " + name)
    expected = STANDARD | {spec} | fixed.keys()
    if package == IOS:
        dll = f"lib/{tfm}/MonoGame.Framework.dll"
        require(files.get(dll, b"")[:2] == b"MZ", "Missing iOS framework")
        expected.update([dll, dll[:-3] + "xml"])
    else:
        hashes = set()
        backend = package.removeprefix(PREFIX)
        for rid, sdl, name in libraries(backend):
            path = "buildTransitive/native/" + name
            expected.add(path)
            check_binary(files[path], rid, backend, sdl)
            digest = hashlib.sha256(files[path]).digest()
            require(digest not in hashes, "Duplicate native variant " + path)
            hashes.add(digest)
    require(expected == files.keys(), f"Unexpected package contents {files.keys() ^ expected}")
    return files


def check_manifest(folder, digest):
    files = {filename(name) for name in IDS}
    require({f.name for f in folder.iterdir()} == files | {"SHA256SUMS"}
            and all(f.is_file() and not f.is_symlink() for f in folder.iterdir()), "Wrong release inventory")
    lines = "".join(hashlib.sha256((folder / filename(name)).read_bytes()).hexdigest()
                    + "  " + filename(name) + "\n" for name in IDS)
    require((folder / "SHA256SUMS").read_bytes() == lines.encode()
            and hashlib.sha256(lines.encode()).hexdigest() == digest, "Invalid manifest or approved digest")


def check_managed():
    source = release.existing(NATIVE, VERSION)
    require(source, "Publish the managed Native preview first")
    with ZipFile(source) as archive:
        commit = ET.fromstring(archive.read(NATIVE + ".nuspec")).find("{*}metadata/{*}repository").get("commit")
    require(re.fullmatch("[0-9a-f]{40}", commit), "Missing managed commit")
    release.payload(source, NATIVE, VERSION, commit)
    release.git("merge-base", "--is-ancestor", commit, "HEAD")
    diff = release.git("diff", "--name-only", commit, "HEAD", "--", "MonoGame.Framework", "MonoGame.props",
                       "native", "external/stb", "build", "Tools/MonoGame.Effect.Compiler")
    require(not diff, "Re-review the framework and native source changes before updating the pairing: " + diff)
    print("Paired framework commit", commit)


def verify(folder, commit, mode, digest=None):
    expected = {filename(package) for package in IDS}
    if mode != "stage":
        expected.add("SHA256SUMS")
        check_manifest(folder, digest)
    require({f.name for f in folder.iterdir()} == expected
            and all(f.is_file() and not f.is_symlink() for f in folder.iterdir()), "Wrong release inventory")
    lines = []
    pending = []
    for package in IDS:
        path = folder / filename(package)
        data = path.read_bytes()
        files = payload(io.BytesIO(data), package, commit)
        if mode == "stage":
            lines.append(hashlib.sha256(data).hexdigest() + "  " + path.name + "\n")
        if mode in ("publish", "indexed"):
            previous = release.existing(package, VERSION)
            if previous is None:
                require(mode == "publish", "Missing indexed " + package)
                pending.append(path)
            else:
                require(payload(previous, package, commit) == files, "Conflicting version of " + package)
    if mode == "stage":
        manifest = "".join(lines).encode()
        (folder / "SHA256SUMS").write_bytes(manifest)
        print("SHA256SUMS", hashlib.sha256(manifest).hexdigest())
    return pending


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    head = release.git("rev-parse", "HEAD")
    if command == "pair":
        check_managed()
    elif command == "stage":
        stage, out = [Path(p).resolve() for p in args]
        assets = {stage / backend / name for backend in BACKENDS for _, _, name in libraries(backend)}
        require({p for p in stage.rglob("*") if p.is_file()} == assets
                and not any(p.is_symlink() for p in stage.rglob("*")), "Incorrect staged native inventory")
        for backend in BACKENDS:
            pack_runtime(backend, stage, out, head)
        verify(out, head, "stage")
    elif command in ("check", "publish", "indexed"):
        directory, approved = args
        if command != "check":
            check_managed()
        items = verify(Path(directory), head, command, approved)
        if command == "publish":
            for item in items:
                subprocess.run(["dotnet", "nuget", "push", str(item), "--source", "https://api.nuget.org/v3/index.json",
                                "--api-key", os.environ["NUGET_API_KEY"]], check=True)
    else:
        raise ValueError(command)
