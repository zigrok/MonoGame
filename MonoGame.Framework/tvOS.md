# Experimental tvOS library build

With the .NET 10 tvOS workload for SDK 27.3 and matching Xcode installed, run
`dotnet build MonoGame.Framework/MonoGame.Framework.tvOS.csproj -c Release`.
The project stays outside the default package matrix. To test another
application with a local feed, run the following from the repository root.

```sh
dotnet pack MonoGame.Framework/MonoGame.Framework.tvOS.csproj -c Release \
  -p:PackLocalTvOS=true -o Artifacts/local-tvos
```

Use an isolated NuGet cache and add that folder as a restore source for
`Zigrok.MonoGame.Framework.tvOS` version `3.8.5-preview.1.tvos.1`.
The package contains the managed assembly, license and third-party notices.
Keep this experimental build local.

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
