#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
version=${1:?version required}
out=${2:?absolute empty output directory required}
[[ $out == /* && -d $out && -z $(ls -A "$out") ]]
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export NUGET_PACKAGES="$scratch/packages"
audit=(-p:NuGetAudit=true -p:NuGetAuditMode=all -p:WarningsAsErrors=NU1900%3BNU1903%3BNU1904%3BNU1905)
for platform in DesktopGL Native Browser WindowsDX; do
    flags=("${audit[@]}")
    if [[ $platform == WindowsDX ]]; then
        flags+=(-p:EnableWindowsTargeting=true)
    fi
    dotnet pack "MonoGame.Framework/MonoGame.Framework.$platform.csproj" -c Release -o "$out" \
        -p:CustomAfterMicrosoftCommonTargets="$PWD/scripts/nuget/Fork.targets" \
        -p:PackageVersion="$version" -p:RepositoryCommit="$(git rev-parse HEAD)" \
        -p:ContinuousIntegrationBuild=true "${flags[@]}" \
        --source https://api.nuget.org/v3/index.json
done
python3 scripts/nuget/release.py check "$out" "$version"
for platform in DesktopGL Native Browser WindowsDX; do
    project="$scratch/$platform"
    mkdir "$project"
    cat > "$project/NuGet.Config" <<XML
<configuration>
  <packageSources><clear/><add key="local" value="$out"/><add key="public" value="https://api.nuget.org/v3/index.json"/></packageSources>
  <packageSourceMapping>
    <packageSource key="local"><package pattern="Zigrok.*"/></packageSource>
    <packageSource key="public"><package pattern="*"/></packageSource>
  </packageSourceMapping>
</configuration>
XML
    tfm=net10.0
    if [[ $platform == WindowsDX ]]; then tfm=net10.0-windows; fi
    cat > "$project/Consumer.csproj" <<XML
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><TargetFramework>$tfm</TargetFramework><EnableWindowsTargeting>true</EnableWindowsTargeting><OutputType>Exe</OutputType></PropertyGroup>
  <ItemGroup><PackageReference Include="Zigrok.MonoGame.Framework.$platform" Version="[$version]"/></ItemGroup>
</Project>
XML
    cat > "$project/Program.cs" <<'CS'
using Microsoft.Xna.Framework;
static void Step(Game game) => game.StepFrame();
System.Action<Game> step = Step;
System.Console.WriteLine(step.Method.Name);
if (typeof(Game).Assembly.GetName().Name != "MonoGame.Framework" || Vector2.One.X != 1)
    throw new System.Exception();
CS
    export NUGET_PACKAGES="$project/cache"
    dotnet restore "$project" --configfile "$project/NuGet.Config" --no-http-cache "${audit[@]}"
    if [[ $platform == WindowsDX ]]; then
        if grep -Eq '"Microsoft[.]NETCore[.](App|Jit)/1[.]' "$project/obj/project.assets.json"; then
            echo "Unexpected legacy runtime dependency in WindowsDX" >&2
            exit 1
        fi
        dotnet build "$project" --no-restore
        [[ $(dotnet msbuild "$project/Consumer.csproj" -getProperty:MonoGamePlatform) == Windows ]]
    else
        dotnet run --project "$project" --no-restore
    fi
    if [[ $platform == DesktopGL ]]; then
        [[ $(dotnet msbuild "$project/Consumer.csproj" -getProperty:MonoGamePlatform) == DesktopGL ]]
    fi
done
