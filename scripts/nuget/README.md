# Framework release checklist

Keep both release switches off until independent QA, ownership verification
and release review. This workflow releases four managed framework packages
as one batch. It never uploads tools, templates, runtime binaries or symbols.

| ID | Library | Consumer check |
| --- | --- | --- |
| Zigrok.MonoGame.Framework.DesktopGL | net10.0 | run and check platform target |
| Zigrok.MonoGame.Framework.Native | netstandard2.1 | run managed smoke check |
| Zigrok.MonoGame.Framework.Browser | net10.0 | run managed smoke check |
| Zigrok.MonoGame.Framework.WindowsDX | net10.0-windows7.0 | cross-build and check platform target |

Use the SDK pinned in nuget.yml and a clean, full Git checkout. From the repository root run

```bash
dotnet build build/Build.csproj
root=$(mktemp -d)
for version in "$(python3 scripts/nuget/release.py preview)" 3.8.5; do
  feed="$root/preview"
  if [[ $version == 3.8.5 ]]; then feed="$root/release"; fi
  mkdir "$feed"
  bash scripts/nuget/pack.sh "$version" "$feed" &&
    python3 -B scripts/nuget/test_release.py "$feed" "$version" || exit 1
done
```

The samples compile Game.StepFrame and use the original assembly name.
They do not launch a window, a browser or a native runtime. Test those
separately with matching binaries. Avoid mixed upstream and fork framework
references. Check tool and content pipeline compatibility independently.

## Before enabling

1. Verify the Zigrok owner, prefix rights and all four IDs on NuGet.org.
   A public profile and missing flat-container entries do not prove ownership.
   Check all artifacts and repository metadata for unintended disclosures.
2. Restore free disk space on the Windows runner. Run the full Build workflow,
   including TestNuGet. Confirm the generated DesktopGL template runs mgcb
   and the temporary package cache is reclaimed. With a disposable local feed
   missing dotnet-mgcb, TestDesktopGL must fail at tool restore before build.
3. Verify the WindowsDX transitive audit and test SharpDX 4.2.0 on Windows.
   Exercise stereo and 3D audio, song completion, video frames and disposal.
   Compare a
   net10.0-windows consumer published for win-x64 with and without
   --self-contained. Inspect the deps file, runtimeconfig and actual shipped
   runtime files. Require independent Windows testing and explicit disposition
   before setting repository variable WINDOWSDX_REVIEWED=true.
4. Protect develop and workflow changes, restrict both GitHub environments
   nuget-preview and nuget-stable to develop, and require independent reviewers
   for stable. Configure a [NuGet trusted policy](https://learn.microsoft.com/en-us/nuget/nuget-org/trusted-publishing)
   per environment for zigrok/MonoGame, workflow nuget.yml, owner Zigrok.
   Limit scopes to the four IDs, allowing new IDs for initial registration only.
   Set NUGET_USER to the policy creator's NuGet username. No permanent key.
5. Enable NUGET_RELEASE_ENABLED=true only after approval. Only the hosted
   publish job can request an identity token. The legacy deploy steps are
   disabled for this fork. Never use artifacts from the triggering Build run.

## Versions and recovery

PRs validate only. A successful Build from a develop push must correspond to
a merged PR. The first merge adding nuget.yml is 3.8.5-preview.1. Each later
first-parent commit increments the suffix, including skipped releases.
To ship preview.1 after setup, rerun its successful Build while that revision
is still approved. Verify the commit before enabling any rerun.

Dispatch nuget.yml from develop with 3.8.5 to rebuild stable from a revision
already published as a complete preview. Validation rebuilds that exact preview
at the same commit. Before any stable push, every published preview file must
match the rebuild byte for byte, except the repository signature entry.
Review the stable environment gate.
After promotion, update BASE and the dispatch confirmation together before
the next release train. Keep workflow history intact.

NuGet pushes are individually irreversible. If interrupted, wait for indexing
and rerun the same revision. The gate checks the full batch before pushing,
ignores only the repository signature when comparing files, skips identical
packages and fails on conflicting contents or service errors. Investigate any
conflict before choosing a new version. Disable NUGET_RELEASE_ENABLED to pause.
