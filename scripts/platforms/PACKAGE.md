# Zigrok MonoGame platform packages

These prereleases extend [the Zigrok fork](https://github.com/zigrok/MonoGame).
Use one backend per application. Keep the package and its matching managed
framework on the same version. Do not mix packages providing MonoGame.Framework.dll.

* Zigrok.MonoGame.Framework.iOS supplies the separate GLES framework and imports
  the Apple framework targets. Reference it directly from the iOS application.
* Zigrok.MonoGame.Runtime.Vulkan supports Windows, Linux and macOS.
* Zigrok.MonoGame.Runtime.Metal supports macOS.
* Zigrok.MonoGame.Runtime.DX12 supports Windows.
* Zigrok.MonoGame.Runtime.Headless supports tests on Windows, Linux and macOS
  with SDL_VIDEODRIVER=dummy and SDL_AUDIODRIVER=dummy.

The desktop packages depend on Zigrok.MonoGame.Framework.Native and support
x64 and arm64, with universal libraries on macOS. Builds without an explicit
runtime identifier select the SDK host. The default ZigrokSdlMode is Sdl3Only.
Set that MSBuild property to Dual in all consuming projects to copy SDL2 under
the canonical name and SDL3 with a -sdl3 suffix. To use the latter, register a
DllImport resolver for mgruntime on the framework assembly before the first
native call. Headless supports SDL3 only. Use clean output and publish directories
when changing variants.

Retain LICENSE.txt, THIRD-PARTY-NOTICES.txt and the applicable licenses directory
when redistributing. Also review the notices from transitive dependencies.
