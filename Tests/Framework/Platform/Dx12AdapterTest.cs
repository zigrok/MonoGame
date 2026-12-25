#if DIRECTX12
using MonoGame.Interop;
using NUnit.Framework;

namespace MonoGame.Tests.Framework.Platform;

[NonParallelizable]
[Category("DX12Adapter")]
internal unsafe class Dx12AdapterTest
{
    // This fixture can also run by itself in session 0, where EnumOutputs fails.
    [Test]
    public void EnumerateAdaptersWithoutRequiringAnOutput()
    {
        var system = MGG.GraphicsSystem_Create();
        Assert.That(system != null);
        try
        {
            int count = 0;
            while (true)
            {
                var adapter = MGG.GraphicsAdapter_Get(system, count);
                if (adapter == null)
                    break;

                MGG.GraphicsAdapter_GetInfo(adapter, out var first);
                MGG.GraphicsAdapter_GetInfo(adapter, out var second);
                Assert.That(first.CurrentDisplayMode.width, Is.Positive);
                Assert.That(first.CurrentDisplayMode.height, Is.Positive);
                Assert.That(second.CurrentDisplayMode, Is.EqualTo(first.CurrentDisplayMode));
                Assert.That(second.MonitorHandle, Is.EqualTo(first.MonitorHandle));
                Assert.That(first.DisplayModeCount, Is.Not.Negative);
                if (first.DisplayModeCount > 0)
                    Assert.That(first.DisplayModes != null);
                count++;
            }
            Assert.That(count, Is.Positive);
        }
        finally
        {
            MGG.GraphicsSystem_Destroy(system);
        }
    }
}
#endif
