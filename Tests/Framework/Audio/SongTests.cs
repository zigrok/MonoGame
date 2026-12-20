// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.

#if VULKAN || DIRECTX12

using System;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Audio;
using NUnit.Framework;
using Microsoft.Xna.Framework.Media;

namespace MonoGame.Tests.Audio
{

    [Category("Song")]
    public class SongTests : AudioTestFixtureBase
    {
        private void RunTests(Song song)
        {
            Assert.AreEqual(3.0f, song.Duration.TotalSeconds, 0.01f);

            // Compare to an independent silent PCM voice on the same mixer.
            // Wall time includes decoder startup and periods when CoreAudio
            // hasn't requested any frames from the process.
            const int sampleRate = 48000;
            using var clock = new DynamicSoundEffectInstance(sampleRate, AudioChannels.Mono);
            clock.SubmitBuffer(new byte[6 * sampleRate * sizeof(short)]);
            clock.Play();
            WaitForAudio(() => clock.ConsumedSampleFrames > 0, "the PCM clock to start");

            // Bind the UI queue before the decoder posts completion to it.
            Threading.EnsureUIThread();
            MediaPlayer.Play(song);
            WaitForAudio(() => MediaPlayer.PlayPosition.TotalSeconds >= 0.05, "song playback to start");
            var start = MediaPlayer.PlayPosition;
            var firstFrame = clock.ConsumedSampleFrames;
            WaitForAudio(() => clock.ConsumedSampleFrames - firstFrame >= sampleRate, "one second of mixer output");
            Assert.AreEqual(MediaState.Playing, MediaPlayer.State);

            MediaPlayer.Pause();
            var frames = clock.ConsumedSampleFrames - firstFrame;
            var paused = MediaPlayer.PlayPosition;
            Assert.AreEqual((double)frames / sampleRate, (paused - start).TotalSeconds, 0.1);
            WaitForAudio(() => clock.ConsumedSampleFrames - firstFrame >= frames + sampleRate / 2,
                "half a second of mixer output during pause");
            Assert.AreEqual(MediaState.Paused, MediaPlayer.State);
            Assert.AreEqual(paused.TotalSeconds, MediaPlayer.PlayPosition.TotalSeconds, 0.05);

            MediaPlayer.Resume();
            WaitForAudio(() => (MediaPlayer.PlayPosition - paused).TotalSeconds >= 1.0, "song playback to resume");
            Assert.AreEqual(MediaState.Playing, MediaPlayer.State);

            // Stop it.
            MediaPlayer.Stop();
            SleepWhileDispatching(100);
            Assert.AreEqual(MediaState.Stopped, MediaPlayer.State);

            // Start it with offset to play the "Three".
            MediaPlayer.Play(song, TimeSpan.FromSeconds(2));
            SleepWhileDispatching(100);
            Assert.AreEqual(MediaState.Playing, MediaPlayer.State);

            // A seek to two seconds must leave at most one second of audio.
            // Keep the original 100 ms margin, measured on the mixer.
            var seekFrame = clock.ConsumedSampleFrames;
            WaitForAudio(() => MediaPlayer.State == MediaState.Stopped ||
                clock.ConsumedSampleFrames - seekFrame >= sampleRate * 11 / 10,
                "the song to finish after seeking", Threading.Run);
            Assert.AreEqual(MediaState.Stopped, MediaPlayer.State);

            // Go back and play "Two" then "One" testing seek.
            MediaPlayer.Play(song, TimeSpan.FromSeconds(1));
            SleepWhileDispatching(1000);
            MediaPlayer.Play(song, TimeSpan.FromSeconds(0));
            SleepWhileDispatching(1000);
            MediaPlayer.Stop();
            SleepWhileDispatching(100);
            Assert.AreEqual(MediaState.Stopped, MediaPlayer.State);
        }

        [Test, RunOnUi]
        public void SongTestOgg()
        {
            var song = _content.Load<Song>("Assets/Audio/Song/one_two_three");
            RunTests(song);
        }

        [Test, RunOnUi]
        public void SongTestMP3()
        {
            string relativePath = "Assets/Audio/Song/one_two_three.mp3";
            string fullPath = Path.GetFullPath(relativePath);
            var path = new System.Uri(fullPath);
            using var song = Song.FromUri("one_two_three", path);

            RunTests(song);
        }
    }
}

#endif
