// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.

#if WINDOWS && DIRECTX
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Media;
using NUnit.Framework;

namespace MonoGame.Tests
{
    [NonParallelizable]
    [Category("WindowsVideo")]
    public class WindowsVideoTest
    {
        [Test]
        public void DecodePaddedH264Frames()
        {
            var previous = GraphicsAdapter.UseDriverType;
            try
            {
                GraphicsAdapter.UseDriverType = GraphicsAdapter.DriverType.FastSoftware;
                using var game = new Game();
                using var graphics = new GraphicsDeviceManager(game);
                game.RunOneFrame();

                // Silent FFmpeg testsrc2 at 24 fps. H.264 decodes 96 rows for 90 visible rows.
                var path = Path.Combine(AppContext.BaseDirectory, "Assets", "Video", "padded-160x90.mp4");
                using var video = new Video(path, 3000f) { Width = 160, Height = 90, FramesPerSecond = 24 };
                using var player = new VideoPlayer { IsMuted = true };
                player.Play(video);
                var first = new byte[160 * 90 * 4];
                var next = new byte[first.Length];
                player.GetTexture().GetData(first);
                var timer = Stopwatch.StartNew();
                while (timer.ElapsedMilliseconds < 2500)
                {
                    Thread.Sleep(50);
                    player.GetTexture().GetData(next);
                    if (!first.SequenceEqual(next))
                        return;
                }
                Assert.Fail("Expected distinct decoded frames at the visible dimensions.");
            }
            finally
            {
                GraphicsAdapter.UseDriverType = previous;
            }
        }
    }
}
#endif
