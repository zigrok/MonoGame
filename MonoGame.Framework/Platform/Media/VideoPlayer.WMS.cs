using Microsoft.Xna.Framework.Graphics;
using SharpDX;
using SharpDX.MediaFoundation;
using SharpDX.Win32;
using System;
using System.Threading;

namespace Microsoft.Xna.Framework.Media
{
    public sealed partial class VideoPlayer : IDisposable
    {
        // Serialize native calls, never the polling delays or shutdown.
        private object _sessionGate;
        private object SessionGate => LazyInitializer.EnsureInitialized(ref _sessionGate);
        private bool _shuttingDown;

        private void ThrowIfShuttingDown()
        {
            if (_shuttingDown)
                throw new ObjectDisposedException(nameof(VideoPlayer));
        }

        private MediaSession _session;
        private AudioStreamVolume _volumeController;
        private PresentationClock _clock;

        // HACK: Need SharpDX to fix this.
        private static readonly Guid AudioStreamVolumeGuid = typeof(AudioStreamVolume).GUID;

        private Callback _callback;

        private class Callback : SharpDX.CallbackBase, IAsyncCallback
        {
            private readonly object _gate = new object();
            private VideoPlayer _player;

            public Callback(VideoPlayer player)
            {
                _player = player;
            }

            public void Detach()
            {
                // Drain any in-flight event before shutting down the native session.
                lock (_gate)
                    _player = null;
            }

            public void Invoke(AsyncResult asyncResultRef)
            {
                lock (_gate)
                {
                    // Media Foundation can deliver a queued event after detachment.
                    if (_player == null)
                        return;

                    var session = _player._session;
                    using (var ev = session.EndGetEvent(asyncResultRef))
                    {
                        if (ev.TypeInfo == MediaEventTypes.SessionTopologyStatus &&
                            ev.Get(EventAttributeKeys.TopologyStatus) == TopologyStatus.Ready)
                            _player.OnTopologyReady();
                    }

                    session.BeginGetEvent(this, null);
                }
            }

            public AsyncCallbackFlags Flags { get; private set; }
            public WorkQueueId WorkQueueId { get; private set; }
        }

        private Texture2D _videoCache;

        private void PlatformInitialize()
        {
            MediaManagerState.CheckStartup();
            MediaFactory.CreateMediaSession(null, out _session);
        }

        private Texture2D PlatformGetTexture()
        {
            var sampleGrabber = _currentVideo.SampleGrabber;

            var texData = sampleGrabber.TextureData;

            if (texData == null)
                return null;

            // NOTE: It's entirely possible that we could lose the d3d context and therefore lose this texture, but it's better than allocating a new texture each call!
            if (_videoCache == null)
                _videoCache = new Texture2D(Game.Instance.GraphicsDevice, _currentVideo.Width, _currentVideo.Height, false, SurfaceFormat.Bgr32);

            _videoCache.SetData(texData);
            
            return _videoCache;
        }

        private void PlatformGetState(ref MediaState result)
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                if (_clock != null)
                {
                    ClockState state;
                    _clock.GetState(0, out state);

                    switch (state)
                    {
                        case ClockState.Running:
                            result = MediaState.Playing;
                            return;

                        case ClockState.Paused:
                            result = MediaState.Paused;
                            return;
                    }
                }

                result = MediaState.Stopped;
            }
        }

        private void PlatformPause()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                _session.Pause();
            }
        }

        private void PlatformPlay()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                // Cleanup the last song first.
                if (State != MediaState.Stopped)
                {
                    _session.Stop();
                    _session.ClearTopologies();
                    _session.Close();
                    if (_volumeController != null)
                    {
                        _volumeController.Dispose();
                        _volumeController = null;
                    }
                    _clock.Dispose();
                }

                //create the callback if it hasn't been created yet
                if (_callback == null)
                {
                    _callback = new Callback(this);
                    _session.BeginGetEvent(_callback, null);
                }

                // Set the new song.
                _session.SetTopology(SessionSetTopologyFlags.Immediate, _currentVideo.Topology);

                // Get the clock.
                using (var clock = _session.Clock)
                    _clock = clock.QueryInterface<PresentationClock>();

                // Start playing.
                var varStart = new Variant();
                _session.Start(null, varStart);

                // we need to dispose of the old texture if we have one
                if (_videoCache != null)
                    _videoCache.Dispose();
                // Create cached texture
                _videoCache = new Texture2D(Game.Instance.GraphicsDevice, _currentVideo.Width, _currentVideo.Height, false, SurfaceFormat.Bgr32);
            }
        }

        private void PlatformResume()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                _session.Start(null, null);
            }
        }

        private void PlatformStop()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                _session.ClearTopologies();
                _session.Stop();
                _session.Close();
                if (_volumeController != null)
                {
                    _volumeController.Dispose();
                    _volumeController = null;
                }
                if (_clock != null)
                {
                    _clock.Dispose();
                }
                _clock = null;
            }
        }

        private void SetChannelVolumes()
        {
            if (_volumeController != null && !_volumeController.IsDisposed)
            {
                float volume = _volume;
                if (IsMuted)
                    volume = 0.0f;

                for (int i = 0; i < _volumeController.ChannelCount; i++)
                {
                    _volumeController.SetChannelVolume(i, volume);
                }
            }
        }

        private void PlatformSetVolume()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                if (_volumeController == null)
                    return;

                SetChannelVolumes();
            }
        }

        private void PlatformSetIsLooped()
        {
            throw new NotImplementedException();
        }

        private void PlatformSetIsMuted()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                if (_volumeController == null)
                    return;

                SetChannelVolumes();
            }
        }

        private TimeSpan PlatformGetPlayPosition()
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                return TimeSpan.FromTicks(_clock.Time);
            }
        }

        private partial void PlatformSetPlayPosition(TimeSpan position)
        {
            lock (SessionGate)
            {
                ThrowIfShuttingDown();
                var wasPaused = State == MediaState.Paused;
                _session.Start(null, new Variant { Value = position.Ticks });
                if (wasPaused)
                    _session.Pause();
            }
        }

        private void PlatformDispose(bool disposing)
        {
            lock (SessionGate)
            {
                if (_shuttingDown)
                    return;
                _shuttingDown = true;
            }

            // No new session users can enter. Drain the callback outside the
            // session gate so native shutdown cannot wait on a lock we hold.
            var callback = _callback;
            callback?.Detach();
            _callback = null;

            // Shutdown can invoke callbacks. Never hold the callback lock here.
            var session = _session;
            _session = null;
            try
            {
                session?.Shutdown();
            }
            finally
            {
                _volumeController?.Dispose();
                _volumeController = null;
                _clock?.Dispose();
                _clock = null;
                session?.Dispose();
                // SharpDX 4.2 Release assumes a native shadow was created.
                if (((ICallbackable)callback)?.Shadow != null)
                    callback.Dispose();
                _videoCache?.Dispose();
                _videoCache = null;
            }
        }

        private void OnTopologyReady()
        {
            if (_session.IsDisposed)
                return;

            // Get the volume interface.
            IntPtr volumeObjectPtr;
            MediaFactory.GetService(_session, MediaServiceKeys.StreamVolume, AudioStreamVolumeGuid, out volumeObjectPtr);
            _volumeController?.Dispose();
            _volumeController = CppObject.FromPointer<AudioStreamVolume>(volumeObjectPtr);

            SetChannelVolumes();
        }
    }
}
