# Experimental tvOS library build

With the .NET 10 tvOS workload for SDK 27.3 and matching Xcode installed, run
`dotnet build MonoGame.Framework/MonoGame.Framework.tvOS.csproj -c Release`.
This is a source-only class library for project references. It is excluded from
package publication and makes no change to the default build matrix.

The target shares UIKit and OpenGL ES with iOS, binds the system OpenAL
framework instead of importing iOS native binaries, and uses the GameController
adapter for extended and micro profiles. The minimum deployment target is
tvOS 16. The SDK deprecates several of these APIs. Phone sensors and file
watching are excluded. Keyboard dialogs, message boxes, media library access
and video use the default stubs and should be treated as unsupported.

A library build does not exercise the application bundle or AOT linker. Before
distribution, test context creation, content loading, streamed audio, controller
reconnection, remote Menu handling and suspend/resume on a simulator and device.

Run `dotnet run --project scripts/tests/TvOSInput` on a .NET 10 host to check
the adapter with simulated controller profiles. UIKit Menu events use the
current controller when available. Micro profiles report Back. Extended
profiles report Start for Menu and Back for Options.
