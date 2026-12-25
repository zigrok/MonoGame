# Platform companion release

These five preview packages are independent of the four-package managed release.
[Package usage](PACKAGE.md) describes the backend and SDL choices. The inventory is fixed
at 3.8.5-preview.1. The existing framework release workflow must stay disabled
while merging this extension if a new managed preview is not intended.

| Package | Native files | Target |
| --- | ---: | --- |
| Zigrok.MonoGame.Runtime.Vulkan | 10 | Windows and Linux x64/arm64 plus universal macOS, SDL2 and SDL3 |
| Zigrok.MonoGame.Runtime.Metal | 2 | Universal macOS, SDL2 and SDL3 |
| Zigrok.MonoGame.Runtime.DX12 | 4 | Windows x64/arm64, SDL2 and SDL3 |
| Zigrok.MonoGame.Runtime.Headless | 5 | Windows and Linux x64/arm64 plus universal macOS, SDL3 |
| Zigrok.MonoGame.Framework.iOS | 0 | GLES framework with Apple targets and exact OpenAL dependency |

Runtime packages include `licenses/SDL3-dependencies.txt` plus the SDL2
equivalent when applicable. These collect embedded notices across supported
platforms, including HIDAPI under its original license. When updating SDL,
review the upstream sources, line ranges and hashes in `sdl_notices.py`.
Use a clean checkout with LF line endings for staging and verification.

## Stage and review

1. Publish and index the matching managed release first. The workflow checks
   the indexed Native package metadata and confirms that its commit is an
   ancestor with unchanged framework, native and compiler inputs. Each desktop
   dependency uses an exact NuGet version range. An iOS application references
   the iOS framework directly and gets the OpenAL native assets through NuGet.
2. Run `python3 -B scripts/platforms/test_package.py` from the repository root.
   Same-repository pull requests touching this workflow run the staging checks.
   Use trusted branches only on the desktop runners. Confirm ordinary repository
   CI and independent review of the exact revision before merging.
3. On protected develop, dispatch **Platform companions** with `stage_run` blank.
   Windows produces stock effect headers once. Native workers compile the pinned
   submodules with each applicable SDL major, matching FAudio builds and distinct
   output directories. Linux runs on each architecture. The Apple runner needs
   Xcode, .NET SDK 10.0.405 with iOS workloads, CMake, Premake 5 and the macOS
   Vulkan SDK 1.4.350.0 in `~/VulkanSDK`. Review the static MoltenVK archive
   digest and license on any SDK change. The Windows desktop test needs an
   interactive session and D3D12 hardware or WARP.
4. Download `companions-<run ID>` and check the SHA-256 of SHA256SUMS against
   the staging summary. In a fresh checkout of the staging commit with recursive
   submodules initialized, run the following commands. Use a separate directory
   outside the checkout for the downloaded artifact.

   ```sh
   python3 -B scripts/platforms/package.py check "$bundle" "$digest"
   python3 -B scripts/platforms/consumer.py "$bundle" "$digest"
   ```

   Test on Windows, Linux and macOS. Use Xvfb plus Mesa Vulkan drivers on a
   headless Linux machine. Confirm the canonical library and SDL3 suffix on
   dual builds, test application startup and check package and binary contents
   for unintended paths, names and redistributable notices. Approval requires
   successful consumer jobs and independent review of the actual frozen files.
   The tests verify Windows Vulkan library selection without requiring a Vulkan
   driver on the WARP VM. Cross-built Windows arm64 and the Intel slice of the
   universal Apple libraries receive static checks, not hardware certification.
   The iOS job compiles consumers for device and simulator. Validate an actual
   linked app separately. Desktop file watching is unavailable on iOS.

## Publish and recover

1. Verify the Zigrok owner, prefix permissions and all five IDs on NuGet.org.
   Create a separate Trusted Publishing policy for zigrok/MonoGame, workflow
   `platforms.yml`, environment `nuget-platform-preview`, restricted to those
   five names. Enable new IDs only for first registration. Configure the GitHub
   environment for protected develop only and require a reviewer. Set NUGET_USER
   to the NuGet account that created the policy.
2. Set environment variables APPROVED_PLATFORM_COMMIT to the full commit,
   APPROVED_PLATFORM_RUN to the successful manual staging run ID, and
   APPROVED_PLATFORM_SHA256 to the lowercase SHA-256 digest of SHA256SUMS.
   Dispatch the workflow again on that same develop commit with `stage_run`
   set to the approved ID. Review the pending deployment. Only this job can
   request an OIDC credential. It never rebuilds or uploads unrelated artifacts.
3. If a push stops, wait for indexing, inspect the exact remaining IDs and use
   the same frozen run and digest. Do not rerun the staging job or replace
   artifacts. All five files are checked before any push. Identical indexed
   payloads are skipped, excluding only NuGet's repository signature.
   Conflicting payloads or service errors stop the batch.
4. Restore versions-only permissions and clear the three approval variables.
   Run `python3 -B scripts/platforms/package.py indexed "$bundle" "$digest"`
   after indexing. Repeat independent clean application restores directly
   from NuGet.org with `python3 -B scripts/platforms/consumer.py "$bundle" "$digest" --indexed`.
   Keep the exact manifest, workflow links and review evidence.

For a subsequent prerelease, update VERSION together with the reviewed managed
release and re-run all checks. This workflow does not promote stable versions.
