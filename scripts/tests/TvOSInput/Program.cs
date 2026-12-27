global using Vector2 = System.Numerics.Vector2;
global using MathHelper = System.Math;
using Microsoft.Xna.Framework.Input;
using GameController;

if (args.Length == 1) EffectManifest.Verify(args[0]);

var remote = new GCController { MicroGamepad = new() };
var pad = new GCController { ExtendedGamepad = new() };
GCController.Controllers = [pad, remote];
GCController.Current = remote;
GamePad.QueueMenuPress();
Check(GamePad.GetState(0).IsButtonUp(Buttons.Back) && GamePad.GetState(1).IsButtonDown(Buttons.Back));
Check(GamePad.GetState(1).IsButtonUp(Buttons.Back));
GCController.Current = pad;
GamePad.QueueMenuPress();
Check(GamePad.GetState(1).IsButtonUp(Buttons.Back) && GamePad.GetState(0).IsButtonDown(Buttons.Start));
var ext = pad.ExtendedGamepad;
ext.ButtonOptions.IsPressed = ext.LeftThumbstickButton.IsPressed = ext.RightThumbstickButton.IsPressed = true;
ext.LeftTrigger.IsPressed = ext.RightTrigger.IsPressed = true;
ext.RightTrigger.Value = .82f;
var state = GamePad.GetState(0);
Check(state.IsButtonUp(Buttons.Start) && state.IsButtonDown(Buttons.Back | Buttons.LeftStick | Buttons.RightStick | Buttons.LeftTrigger | Buttons.RightTrigger));
Check(state.Triggers.Right == .82f);
GCController.Controllers = [remote];
Check(!GamePad.GetState(0).IsConnected && GamePad.GetState(1).IsConnected);
GCController.Controllers = [remote, new GCController { ExtendedGamepad = new() }];
Check(GamePad.GetState(0).IsConnected && (int)remote.PlayerIndex == 1);
Console.WriteLine("Passed menu ownership, release, extended buttons, analog trigger, unplug and replacement.");
static void Check(bool ok, [System.Runtime.CompilerServices.CallerArgumentExpression(nameof(ok))] string expression = "")
{
    if (!ok) throw new InvalidOperationException(expression);
}

// Compile the production input adapter against minimal stand-ins for the
// platform objects so the polling order can be tested without Apple hardware.
static class VectorExtensions { public static void Normalize(this ref Vector2 v) => v = Vector2.Normalize(v); }
namespace GameController
{
    enum GCControllerPlayerIndex { Unset = -1 }
    class GCController
    {
        public static GCController[] Controllers;
        public static GCController Current;
        public GCControllerPlayerIndex PlayerIndex = GCControllerPlayerIndex.Unset;
        public Profile ExtendedGamepad;
        public Profile MicroGamepad { get => ExtendedGamepad == null ? field : throw new InvalidCastException(); set; }
        public Profile Gamepad => null;
    }
    class Profile
    {
        public Key ButtonA = new(), ButtonB = new(), ButtonX = new(), ButtonY = new(), LeftShoulder = new(), RightShoulder = new(), LeftTrigger = new(), RightTrigger = new(), ButtonMenu = new(), ButtonOptions = new(), LeftThumbstickButton = new(), RightThumbstickButton = new();
        public Axes DPad = new(), Dpad = new(), LeftThumbstick = new(), RightThumbstick = new();
    }
    class Axes { public Key XAxis = new(), YAxis = new(), Left = new(), Right = new(), Down = new(), Up = new(); }
    class Key { public bool IsPressed; public float Value; }
}
