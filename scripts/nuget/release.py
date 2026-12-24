"""Validate the complete batch before allowing any write to NuGet."""
import io
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from zipfile import ZipFile

BASE = "3.8.5"
REPO = "https://github.com/zigrok/MonoGame"
PLATFORMS = {"DesktopGL": "net10.0", "Browser": "net10.0", "Native": "netstandard2.1",
             "WindowsDX": "net10.0-windows7.0"}
WINDOWS = {"SharpDX" + suffix: "4.2.0" for suffix in
           ("", ".DXGI", ".Direct2D1", ".Direct3D11", ".MediaFoundation", ".XAudio2", ".XInput")}
DESKTOP = {"MonoGame.Library.OpenAL": "1.24.3.4", "MonoGame.Library.SDL": "2.32.10.2",
           "NVorbis": "0.10.4"}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def preview():
    history = git("rev-list", "--first-parent", "HEAD").splitlines()
    # First merge introducing this workflow is preview.1, even if develop
    # advanced during review. Retries and PR runs cannot consume numbers.
    first = git("log", "--first-parent", "--diff-filter=A", "--format=%H",
                "--", ".github/workflows/nuget.yml").splitlines()[-1]
    distance = history.index(first) + 1
    return f"{BASE}-preview.{distance}"


def payload(source, package, version, commit):
    with ZipFile(source) as archive:
        names = archive.namelist()
        if len(names) != len(set(n.lower() for n in names)):
            raise ValueError("Duplicate package entry")
        files = {n: archive.read(n) for n in names if n != ".signature.p7s"}
    meta = ET.fromstring(files[package + ".nuspec"]).find("{*}metadata")
    repo = meta.find("{*}repository")
    if (meta.findtext("{*}id") != package or meta.findtext("{*}version") != version
            or repo.get("url") != REPO or repo.get("commit") != commit
            or meta.findtext("{*}license") != "MS-PL"
            or meta.findtext("{*}authors") != "MonoGame Team,Zigrok"):
        raise ValueError(f"Unexpected metadata for {package}")
    platform = package.split(".")[-1]
    deps = {d.get("id"): d.get("version") for d in meta.iterfind(".//{*}dependency")}
    if deps != {"DesktopGL": DESKTOP, "WindowsDX": WINDOWS}.get(platform, {}):
        raise ValueError(f"Review dependencies for {package}")
    expected = {"LICENSE.txt", "THIRD-PARTY-NOTICES.txt", "FORK.md", "Icon.png",
                package + ".nuspec", "_rels/.rels", "[Content_Types].xml",
                "package/services/metadata/core-properties/nuget.psmdcp"}
    expected.update(f"lib/{PLATFORMS[platform]}/MonoGame.Framework.{ext}" for ext in ("dll", "xml"))
    if platform in ("DesktopGL", "WindowsDX"):
        expected.add(f"build/{package}.targets")
    if files.keys() != expected:
        raise ValueError(f"Unexpected contents for {package}: {files.keys() ^ expected}")
    return files


def existing(package, version):
    name = package.lower()
    url = f"https://api.nuget.org/v3-flatcontainer/{name}/{version}/{name}.{version}.nupkg"
    try:
        with urlopen(url, timeout=30) as response:
            return io.BytesIO(response.read())
    except HTTPError as error:
        if error.code != 404:
            raise
        return None


def pending(folder, version, commit, online):
    if not re.fullmatch(re.escape(BASE) + r"(-preview\.[1-9][0-9]*)?", version):
        raise ValueError("Unexpected version")
    packages = {f"Zigrok.MonoGame.Framework.{p}": folder / f"Zigrok.MonoGame.Framework.{p}.{version}.nupkg"
                for p in PLATFORMS}
    if set(folder.iterdir()) != set(packages.values()):
        raise ValueError("Wrong package set")
    candidate = preview() if online and version == BASE else None
    result = []
    for package, path in packages.items():
        if path.is_symlink():
            raise ValueError("Unexpected link")
        local = payload(path, package, version, commit)
        if candidate:
            remote = existing(package, candidate)
            if remote is None:
                raise ValueError("Publish matching preview first")
            rebuilt = folder.parent / "preview" / f"{package}.{candidate}.nupkg"
            if rebuilt.is_symlink() or not rebuilt.is_file():
                raise ValueError(f"Missing trusted preview rebuild for {package}")
            if payload(remote, package, candidate, commit) != payload(rebuilt, package, candidate, commit):
                raise ValueError(f"Published preview {package} differs from rebuild")
        remote = existing(package, version) if online else None
        if remote is None:
            result.append(path)
        elif payload(remote, package, version, commit) != local:
            raise ValueError(f"Existing {package} differs, refusing release")
        else:
            print(f"Already published identical {package} {version}")
    return result


def publish(folder, version, commit):
    # Materialize the entire validated batch before the first irreversible push.
    items = pending(folder, version, commit, True)
    for item in items:
        subprocess.run(["dotnet", "nuget", "push", str(item), "--source",
                        "https://api.nuget.org/v3/index.json", "--api-key",
                        os.environ["NUGET_API_KEY"]], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["preview"]:
        print(preview())
        sys.exit()
    if sys.argv[1:] == ["version"]:
        print(BASE if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" else preview())
        sys.exit()
    mode, directory, requested = sys.argv[1:]
    if mode not in ("check", "publish"):
        raise ValueError(mode)
    commit = git("rev-parse", "HEAD")
    if mode == "publish":
        if requested not in (BASE, preview()):
            raise ValueError(requested)
        publish(Path(directory), requested, commit)
    else:
        pending(Path(directory), requested, commit, False)
