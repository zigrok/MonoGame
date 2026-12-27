using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

internal static class EffectManifest
{
    // Inspect the built library on the host without loading UIKit or a simulator.
    public static void Verify(string path)
    {
        using var file = File.OpenRead(path);
        using var pe = new PEReader(file);
        var metadata = pe.GetMetadataReader();
        var names = metadata.ManifestResources.Select(metadata.GetManifestResource)
            .Where(resource => resource.Implementation.IsNil)
            .Select(resource => metadata.GetString(resource.Name)).ToHashSet();
        foreach (var effect in new[] { "AlphaTest", "Basic", "DualTexture", "EnvironmentMap", "Skinned", "Sprite" })
        {
            var expected = $"Microsoft.Xna.Framework.Platform.Graphics.Effect.Resources.{effect}Effect.ogl.mgfxo";
            if (!names.Contains(expected))
                throw new InvalidDataException($"Missing embedded effect: {expected}");
        }
        Console.WriteLine("Verified tvOS built-in effect resources.");
    }
}
