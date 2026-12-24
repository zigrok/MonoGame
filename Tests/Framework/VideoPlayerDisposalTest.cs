// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.

#if WINDOWS && DIRECTX
using System;
using System.Reflection;
using System.Runtime.CompilerServices;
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
