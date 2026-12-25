"""Build native release inputs in a clean checkout. Never publish from these workers."""
import ctypes
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from package import BACKENDS, LIB, ROOT, VERSION, check_binary, require

ENGINE = ROOT / "native/monogame"
PROJECTS = {"Metal": "desktopmetal", "Vulkan": "desktopvk", "DX12": "windowsdx", "Headless": "desktopheadless"}
API = {"Metal": 3, "Vulkan": 2, "DX12": 4, "Headless": 6}
SDL = {2: 5210, 3: 3004016}  # SDL2 uses major*1000 + minor*100 + patch.
SYSTEM = {"win32": "win", "linux": "linux", "darwin": "osx"}[sys.platform]
ARCH = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}[platform.machine().lower()]
HOST = "osx" if SYSTEM == "osx" else SYSTEM + "-" + ARCH
MOLTENVK_SHA256 = "2bc0ce3453923c6551890785ab56667f94d3d849b1d4638895c8f984b2daa9ae"


def run(*args, cwd=ROOT):
    subprocess.run(list(map(str, args)), cwd=cwd, check=True)


def probe(path, backend, major):
    # Never load two SDL builds in the same process, especially on Cocoa.
    library = ctypes.CDLL(str(path.resolve()))
    require(library.MGP_Platform_GetGraphicsBackend() == API[backend], "Wrong graphics backend")
    require(library.MGP_Platform_GetSdlVersion() == SDL[major], "Wrong SDL version")
    print(backend, path.name, SDL[major])


def dependencies(sdl, arch):
    source = ENGINE / "external" / ("sdl2/sdl" if sdl == 2 else "sdl3")
    audio = ENGINE / "external/faudio"
    options = ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
               "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"]
    suffix = ""
    if SYSTEM == "win":
        # Let CMake discover the installed Visual Studio generation. Match
        # the v143 toolset used by the runtime projects on both architectures.
        options += ["-A", arch, "-T", "v143",
                    "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded"]
        suffix = arch
    if SYSTEM == "osx":
        options += ["-DCMAKE_OSX_ARCHITECTURES=x86_64;arm64", "-DCMAKE_OSX_DEPLOYMENT_TARGET=10.15",
                    "-DCMAKE_C_FLAGS=-Wno-deprecated-declarations -Wno-gnu-folding-constant -Wno-tautological-compare"]

    for src, dest, extra in [
        (source, "build", ["-DSDL_STATIC=ON", "-DSDL_SHARED=OFF", "-DSDL_TEST_LIBRARY=OFF",
                           "-DSDL_TESTS=OFF", "-DSDL_TEST=OFF", "-DSDL_FORCE_STATIC_VCRT=ON"]),
        (audio, "build" if sdl == 2 else "build-sdl3",
         ["-DBUILD_SHARED_LIBS=OFF", "-DBUILD_SDL3=" + ("ON" if sdl == 3 else "OFF"),
          f"-DSDL{sdl}_INCLUDE_DIRS={(source / 'include').as_posix()}", f"-DSDL{sdl}_LIBRARIES="]
         + (["-DCMAKE_C_FLAGS_RELEASE=/MT /O2 /Ob2 /DNDEBUG"] if SYSTEM == "win" else [])),
    ]:
        folder = src / dest / suffix
        require(not folder.exists(), f"Expected clean dependency build directory {folder}")
        run("cmake", "-S", src, "-B", folder, *options, *extra)
        run("cmake", "--build", folder, "--config", "Release", "--parallel", "2")


def native(out):
    require(not (ROOT / "Artifacts/native/mgruntime").exists(), "Expected clean native output")
    if SYSTEM == "win":
        run("dotnet", "run", "--project", "build/Build.csproj", "--", "--target=Build DX12 Shaders")
        run("dotnet", "run", "--project", "build/Build.csproj", "--", "--target=Build Vulkan Shaders")
    if SYSTEM == "osx":
        sdk = Path(os.environ["VULKAN_SDK"])
        archive = sdk / "lib/MoltenVK.xcframework/macos-arm64_x86_64/libMoltenVK.a"
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == MOLTENVK_SHA256, "Unreviewed MoltenVK archive")
    else:
        os.environ["VULKAN_SDK"] = str(ENGINE / "external/vulkan-headers")

    # Both macOS architectures are linked into one dylib. Windows cross-builds
    # ARM64 with the existing VS toolchain. Linux builds run on each architecture.
    archs = ["x64", "arm64"] if SYSTEM == "win" else [ARCH]
    for major in (2, 3):
        for arch in archs:
            dependencies(major, arch)
        run("premake5", f"--sdl={major}", f"--arch={ARCH}", "vs2022" if SYSTEM == "win" else "gmake", cwd=ENGINE)
        for backend, project in PROJECTS.items():
            if HOST not in BACKENDS[backend] or (backend == "Headless" and major == 2):
                continue
            for arch in archs:
                if SYSTEM == "win":
                    run("msbuild", project + ".vcxproj", "/p:Configuration=Release", f"/p:Platform={arch}",
                        "/p:PlatformToolset=v143", cwd=ENGINE)
                else:
                    run("make", "config=release", "-j2", project, cwd=ENGINE)
                variant = project + ("-sdl2" if major == 2 else "")
                sub = {"win": f"windows/{arch}", "linux": f"linux/{arch}", "osx": "macosx"}[SYSTEM]
                source = ROOT / "Artifacts/native/mgruntime" / variant / sub / "Release" / LIB[SYSTEM]
                rid = "osx" if SYSTEM == "osx" else SYSTEM + "-" + arch
                destination = out / backend / rid / f"sdl{major}" / source.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                if SYSTEM == "osx":
                    linked = subprocess.check_output(["otool", "-L", str(destination)], text=True)
                    for line in linked.splitlines():
                        if line.startswith("\t"):
                            require(line.strip().startswith(("/System/Library/", "/usr/lib/", "@rpath/libmgruntime.dylib ")),
                                    "Non-system dependency: " + line)
                    run("codesign", "--force", "--sign", "-", "--timestamp=none", destination)
                    run("codesign", "--verify", "--strict", "--all-architectures", destination)
                if SYSTEM == "linux":
                    linked = subprocess.check_output(["ldd", "-r", str(destination)], text=True)
                    require(not any(s in linked for s in ("undefined symbol", "not found", "libSDL", "libFAudio")), linked)
                check_binary(destination.read_bytes(), rid, backend, major)
                if rid == HOST:
                    run(sys.executable, __file__, "probe", destination, backend, major)


def ios(out):
    run("dotnet", "pack", "MonoGame.Framework/MonoGame.Framework.iOS.csproj", "-c", "Release", "-o", out,
        "-p:CustomAfterMicrosoftCommonTargets=" + str(ROOT / "scripts/platforms/iOS.targets"),
        "-p:Version=" + VERSION, "-p:RepositoryCommit=" + subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "-p:ContinuousIntegrationBuild=true", "-p:NuGetAuditMode=all",
        "-p:WarningsAsErrors=NU1900%3BNU1901%3BNU1902%3BNU1903%3BNU1904%3BNU1905",
        "--source", "https://api.nuget.org/v3/index.json")


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
    else:
        {"native": native, "ios": ios}[sys.argv[1]](Path(sys.argv[2]).resolve())
