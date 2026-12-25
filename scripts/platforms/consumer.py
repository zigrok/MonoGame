"""Restore from a clean cache, check exact copies and exercise the selected packaged backend."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.sax.saxutils import quoteattr
from zipfile import ZipFile

from build import API, HOST, SYSTEM, run
from package import BACKENDS, HERE, IDS, IOS, LIB, PREFIX, VERSION, check_manifest, filename, require

PROGRAM = """using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using MonoGame.Framework.Utilities;

if (args[1] != "-")
    NativeLibrary.SetDllImportResolver(typeof(Game).Assembly, (name, _, _) =>
        name == "mgruntime" ? NativeLibrary.Load(Path.Combine(AppContext.BaseDirectory, args[1])) : IntPtr.Zero);
if ((int)PlatformInfo.GraphicsBackend != int.Parse(args[0]))
    throw new Exception("Incorrect native backend");
Console.WriteLine(PlatformInfo.GraphicsBackend);
if (args[2] == "render")
{
    using var game = new Game();
    using var graphics = new GraphicsDeviceManager(game);
    game.RunOneFrame();
    if (game.GraphicsDevice.GraphicsDeviceStatus != GraphicsDeviceStatus.Normal)
        throw new Exception("Presentation failed");
}
"""


def smoke(feed, package, root, mode):
    folder = root / (package + mode)
    folder.mkdir()
    is_ios = package == IOS
    output = folder / "result"
    project = folder / "Consumer.csproj"
    project.write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>{'net10.0-ios' if is_ios else 'net10.0'}</TargetFramework>
    <OutputType>{'Library' if is_ios else 'Exe'}</OutputType>
    <ZigrokSdlMode>{mode}</ZigrokSdlMode>
    <NuGetAuditMode>all</NuGetAuditMode>
    <WarningsAsErrors>NU1608;NU1900;NU1901;NU1902;NU1903;NU1904;NU1905</WarningsAsErrors>
  </PropertyGroup>
  <ItemGroup><PackageReference Include="{package}" Version="[{VERSION}]"/></ItemGroup>
</Project>""")
    (folder / "Program.cs").write_text("public class Consumer : Microsoft.Xna.Framework.Game { }" if is_ios else PROGRAM)
    run("dotnet", "restore", project, "--no-http-cache", "--configfile", root / "NuGet.Config", cwd=folder)
    if is_ios:
        for rid in ("iossimulator-arm64", "ios-arm64"):
            run("dotnet", "build", project, "-c", "Release", "-r", rid, cwd=folder)
        value = subprocess.check_output(["dotnet", "msbuild", str(project), "-getProperty:AppBundleExtraOptions"],
                                        text=True, cwd=folder)
        require("-framework CoreAudio -framework AudioToolbox" in value, "Missing iOS linkage")
        return
    run("dotnet", "publish", project, "-c", "Release", "--no-restore", "-o", output, cwd=folder)
    backend = package.removeprefix(PREFIX)
    lib = LIB[SYSTEM]
    expected = {lib: 3} if mode == "Sdl3Only" else {lib: 2, lib.replace("mgruntime", "mgruntime-sdl3"): 3}
    require({p.name for p in output.glob("*mgruntime*")} == expected.keys(), "Unexpected native file selection")
    with ZipFile(feed / filename(package)) as archive:
        for name, major in expected.items():
            require((output / name).read_bytes() == archive.read(f"buildTransitive/native/{HOST}/sdl{major}/{lib}"),
                    "Published binary does not match reviewed package")
            run(sys.executable, HERE / "build.py", "probe", output / name, backend, major, cwd=folder)
            env = {**os.environ, "SDL_AUDIODRIVER": "dummy"}
            if backend == "Headless":
                env["SDL_VIDEODRIVER"] = "dummy"
            # Windows WARP implements D3D12, not Vulkan.
            action = "identify" if backend == "Vulkan" and SYSTEM == "win" else "render"
            subprocess.run(["dotnet", "Consumer.dll", str(API[backend]), "-" if name == lib else name, action],
                           check=True, timeout=90, cwd=output, env=env)


def cross_publish(feed, root):
    """Exercise an SDK class library without the consuming application's target RID."""
    root = root.resolve()
    package = PREFIX + "Headless"
    reference = f'<PackageReference Include="{package}" Version="[{VERSION}]"/>'
    library = root / "Library"
    library.mkdir()
    (library / "Library.csproj").write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup>
  <ItemGroup>{reference}</ItemGroup>
</Project>""")
    with ZipFile(feed / filename(package)) as archive:
        expected = archive.read("buildTransitive/native/linux-x64/sdl3/libmgruntime.so")
    for kind, direct in (("Exe", ""), ("WinExe", reference)):
        app = root / kind
        app.mkdir()
        project = app / "Application.csproj"
        project.write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <OutputType>{kind}</OutputType>
    <NuGetAuditMode>all</NuGetAuditMode>
    <WarningsAsErrors>NU1608;NU1900;NU1901;NU1902;NU1903;NU1904;NU1905</WarningsAsErrors>
  </PropertyGroup>
  <ItemGroup><ProjectReference Include="../Library/Library.csproj"/>{direct}</ItemGroup>
</Project>""")
        (app / "Program.cs").write_text(PROGRAM)
        run("dotnet", "publish", project, "-r", "linux-x64", "--self-contained", "true",
            "-c", "Release", "-o", app / "output", cwd=app)
        require(not list((library / "bin").rglob("*mgruntime*")), "Class library copied a native runtime")
        for folder in (app / "bin/Release/net10.0/linux-x64", app / "output"):
            files = list(folder.rglob("*mgruntime*"))
            require(files == [folder / "libmgruntime.so"] and files[0].read_bytes() == expected,
                    f"Wrong native assets for cross-target {kind} in {folder}")


def test(feed, root, indexed):
    (root / "global.json").write_text('{"sdk":{"version":"10.0.405","rollForward":"disable"}}')
    os.environ["NUGET_PACKAGES"] = str(root / "cache")
    os.environ["NUGET_HTTP_CACHE_PATH"] = str(root / "http")
    local, mapping = "", ""
    if not indexed:
        local = f'<add key="stage" value={quoteattr(str(feed))}/>'
        ids = "".join(f'<package pattern="{p}"/>' for p in IDS)
        mapping = f'<packageSource key="stage">{ids}</packageSource>'
    (root / "NuGet.Config").write_text(f"""<configuration>
  <packageSources><clear/>{local}
    <add key="public" value="https://api.nuget.org/v3/index.json"/></packageSources>
  <packageSourceMapping>
    {mapping}
    <packageSource key="public"><package pattern="*"/></packageSource>
  </packageSourceMapping>
</configuration>""")
    for backend, rids in BACKENDS.items():
        if HOST in rids:
            smoke(feed, PREFIX + backend, root, "Sdl3Only")
            if backend != "Headless":
                smoke(feed, PREFIX + backend, root, "Dual")
    if SYSTEM == "osx":
        cross_publish(feed, root)
        smoke(feed, IOS, root, "")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as scratch:
        feed = Path(sys.argv[1]).resolve()
        check_manifest(feed, sys.argv[2])
        require(sys.argv[3:] in ([], ["--indexed"]), "Unknown consumer option")
        test(feed, Path(scratch), bool(sys.argv[3:]))
