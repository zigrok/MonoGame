// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.

#if WINDOWS && DIRECTX
using System;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Xna.Framework.Media;
using NUnit.Framework;

namespace MonoGame.Tests
{
    public class VideoPlayerDisposalTest
    {
        private const BindingFlags Instance = BindingFlags.NonPublic | BindingFlags.Instance;

        [Test]
        public void SessionResourcesBelongToOnePlayer()
        {
            foreach (var name in new[] { "_session", "_callback", "_volumeController", "_clock" })
                Assert.NotNull(typeof(VideoPlayer).GetField(name, Instance), name);
        }

        private static VideoPlayer CreateStartingPlayer()
        {
            // A selected video with no running clock exercises the startup poll.
            var player = (VideoPlayer)RuntimeHelpers.GetUninitializedObject(typeof(VideoPlayer));
            typeof(VideoPlayer).GetField("_currentVideo", Instance).SetValue(
                player, RuntimeHelpers.GetUninitializedObject(typeof(Video)));
            return player;
        }

        [TestCase(1)]
        [TestCase(5)]
        public void DisposalInterruptsStartupBeforeTimeoutCleanup(int interruptAt)
        {
            using var player = CreateStartingPlayer();
            var poll = typeof(VideoPlayer).GetMethod("WaitForPlaybackStart", Instance)
                .CreateDelegate<Action<Action<int>>>(player);
            using var waiting = new ManualResetEventSlim();
            using var resume = new ManualResetEventSlim();
            var count = 0;
            var startup = Task.Run(() => poll(_ =>
            {
                if (++count == interruptAt)
                {
                    waiting.Set();
                    Assert.IsTrue(resume.Wait(TimeSpan.FromSeconds(5)));
                }
            }));

            try
            {
                Assert.IsTrue(waiting.Wait(TimeSpan.FromSeconds(5)));
                Assert.IsTrue(Task.Run(player.Dispose).Wait(TimeSpan.FromSeconds(3)),
                    "Disposal must not wait for the startup poll.");
            }
            finally
            {
                resume.Set();
            }

            Assert.Throws<ObjectDisposedException>(() => startup.WaitAsync(TimeSpan.FromSeconds(3)).GetAwaiter().GetResult());
            Assert.AreEqual(interruptAt, count);
        }

        [Test]
        public void StopAndStateAfterDisposalRejectAccessToReleasedSession()
        {
            var player = CreateStartingPlayer();
            player.Dispose();
            Assert.Throws<ObjectDisposedException>(() => player.Stop());
            Assert.Throws<ObjectDisposedException>(() => { _ = player.State; });
            Assert.Throws<ObjectDisposedException>(() => player.Play(player.Video));
            player.Dispose();
        }

        [TestCase(false)]
        [TestCase(true)]
        public void LateEventCannotReachDisposedPlayerOrReplacement(bool createShadow)
        {
            // Exercise the actual managed callback without starting Media Foundation.
            var field = typeof(VideoPlayer).GetField("_callback", Instance | BindingFlags.Static);
            var owner = field.FieldType.GetField("_player", Instance);
            var first = (VideoPlayer)RuntimeHelpers.GetUninitializedObject(typeof(VideoPlayer));
            var callback = Activator.CreateInstance(field.FieldType, first);
            field.SetValue(first, callback);
            if (createShadow)
                SharpDX.CppObject.ToCallbackPtr<SharpDX.MediaFoundation.IAsyncCallback>((SharpDX.ICallbackable)callback);
            first.Dispose();
            first.Dispose();
            Assert.IsTrue(first.IsDisposed);
            Assert.IsNull(field.GetValue(first));
            Assert.IsNull(owner.GetValue(callback));

            using (var next = (VideoPlayer)RuntimeHelpers.GetUninitializedObject(typeof(VideoPlayer)))
            {
                Assert.IsNull(field.GetValue(next));
                var replacement = Activator.CreateInstance(field.FieldType, next);
                field.SetValue(next, replacement);
                field.FieldType.GetMethod("Invoke").Invoke(callback, new object[] { null });
                Assert.AreSame(next, owner.GetValue(replacement));
                Assert.AreSame(replacement, field.GetValue(next));
            }
        }
    }
}
#endif
