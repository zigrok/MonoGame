# Zigrok MonoGame framework

Zigrok maintains this fork of [MonoGame](https://github.com/MonoGame/MonoGame).
See the [fork source](https://github.com/zigrok/MonoGame), LICENSE.txt and THIRD-PARTY-NOTICES.txt.

Use one framework package per application. Remove other packages providing
MonoGame.Framework.dll, including transitive references, before switching.
The assembly name and Microsoft.Xna.Framework namespaces are unchanged.
DesktopGL uses SDL and OpenAL.
Native and Browser contain managed code only. Supply matching native binaries
from the same revision separately, including the selected graphics backend.
WindowsDX requires Windows and the Windows Desktop runtime.
WindowsDX uses SharpDX 4.2.0. Align any direct SharpDX references and rebuild.
For stereo, use `Speakers.FrontLeft | Speakers.FrontRight` in place of
`Speakers.Stereo` from SharpDX 4.0.1.
