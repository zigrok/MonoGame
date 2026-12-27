// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.
using GameController;
using System.Runtime.CompilerServices;
using System.Linq;

namespace Microsoft.Xna.Framework.Input
{
    static partial class GamePad
    {
        // UIPress has no player index. Capture the active device when UIKit
        // delivers the event, before polling another slot can consume it.
        private static readonly ConditionalWeakTable<GCController, object> PendingMenus = new();

        internal static void QueueMenuPress()
        {
            var controller = GCController.Current
                ?? GCController.Controllers.FirstOrDefault(c => c.ExtendedGamepad == null && c.MicroGamepad != null)
                ?? GCController.Controllers.FirstOrDefault();
            if (controller != null)
                PendingMenus.GetOrCreateValue(controller);
        }

        private static int PlatformGetMaxNumberOfGamePads ()
        {
            return 4;
        }

        private static void AssignIndex(GCControllerPlayerIndex index)
        {
            // Check all existing assignments before claiming an unassigned device.
            GCController available = null;
            foreach (var controller in GCController.Controllers)
            {
                if (controller.PlayerIndex == index)
                    return;
                if (controller.PlayerIndex == GCControllerPlayerIndex.Unset && available == null)
                    available = controller;
            }
            if (available != null)
                available.PlayerIndex = index;
        }

        private static GamePadCapabilities PlatformGetCapabilities(int index)
        {
            var ind = (GCControllerPlayerIndex)index;

            AssignIndex(ind);

            foreach (var controller in GCController.Controllers)
            {
                if (controller == null)
                    continue;
                if (controller.PlayerIndex == ind)
                    return GetCapabilities(controller);
            }
            return new GamePadCapabilities { IsConnected = false };
        }
               
        private static GamePadState PlatformGetState(int index, GamePadDeadZone leftDeadZoneMode, GamePadDeadZone rightDeadZoneMode)
        {
            var ind = (GCControllerPlayerIndex)index;


            var buttons = Buttons.None;
            bool connected = false;
            ButtonState Up = ButtonState.Released;
            ButtonState Down = ButtonState.Released;
            ButtonState Left = ButtonState.Released;
            ButtonState Right = ButtonState.Released;

            Vector2 leftThumbStickPosition = Vector2.Zero;
            Vector2 rightThumbStickPosition = Vector2.Zero;

            float leftTriggerValue = 0;
            float rightTriggerValue = 0;

            AssignIndex(ind);

            foreach  (var controller in GCController.Controllers) {

                if (controller == null)
                    continue;

                if (controller.PlayerIndex != ind)
                    continue;

                var pad = controller.ExtendedGamepad;
                // The simulator can alias both properties to one extended profile.
                var remote = pad == null ? controller.MicroGamepad : null;
                var legacy = pad == null && remote == null ? controller.Gamepad : null;
                if (pad == null && legacy == null && remote == null)
                    continue;

                connected = true;
                if (PendingMenus.Remove(controller))
                    buttons |= pad != null ? Buttons.Start : Buttons.Back;

                if (pad != null)
                {
                    if (pad.ButtonA.IsPressed)
                        buttons |= Buttons.A;
                    if (pad.ButtonB.IsPressed)
                        buttons |= Buttons.B;
                    if (pad.ButtonX.IsPressed)
                        buttons |= Buttons.X;
                    if (pad.ButtonY.IsPressed)
                        buttons |= Buttons.Y;

                    if (pad.LeftShoulder.IsPressed)
                        buttons |= Buttons.LeftShoulder;
                    if (pad.RightShoulder.IsPressed)
                        buttons |= Buttons.RightShoulder;

                    if (pad.ButtonMenu.IsPressed)
                        buttons |= Buttons.Start;
                    if (pad.ButtonOptions?.IsPressed == true)
                        buttons |= Buttons.Back;
                    if (pad.LeftThumbstickButton?.IsPressed == true)
                        buttons |= Buttons.LeftStick;
                    if (pad.RightThumbstickButton?.IsPressed == true)
                        buttons |= Buttons.RightStick;
                    if (pad.LeftTrigger.IsPressed)
                        buttons |= Buttons.LeftTrigger;
                    if (pad.RightTrigger.IsPressed)
                        buttons |= Buttons.RightTrigger;

                    Up = pad.DPad.Up.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Down = pad.DPad.Down.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Left = pad.DPad.Left.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Right = pad.DPad.Right.IsPressed ? ButtonState.Pressed : ButtonState.Released;

                    leftThumbStickPosition.X = pad.LeftThumbstick.XAxis.Value;
                    leftThumbStickPosition.Y = pad.LeftThumbstick.YAxis.Value;

                    rightThumbStickPosition.X = pad.RightThumbstick.XAxis.Value;
                    rightThumbStickPosition.Y = pad.RightThumbstick.YAxis.Value;

                    leftTriggerValue = pad.LeftTrigger.Value;
                    rightTriggerValue = pad.RightTrigger.Value;
                }
                else if (legacy != null)
                {
                    if (legacy.ButtonA.IsPressed)
                        buttons |= Buttons.A;
                    if (legacy.ButtonB.IsPressed)
                        buttons |= Buttons.B;
                    if (legacy.ButtonX.IsPressed)
                        buttons |= Buttons.X;
                    if (legacy.ButtonY.IsPressed)
                        buttons |= Buttons.Y;
                    if (legacy.LeftShoulder.IsPressed)
                        buttons |= Buttons.LeftShoulder;
                    if (legacy.RightShoulder.IsPressed)
                        buttons |= Buttons.RightShoulder;
                    Up = legacy.DPad.Up.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Down = legacy.DPad.Down.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Left = legacy.DPad.Left.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Right = legacy.DPad.Right.IsPressed ? ButtonState.Pressed : ButtonState.Released;

                }
                else if (remote != null)
                {
                    if (remote.ButtonA.IsPressed)
                        buttons |= Buttons.A;
                    if (remote.ButtonX.IsPressed)
                        buttons |= Buttons.X;
                    Up = remote.Dpad.Up.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Down = remote.Dpad.Down.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Left = remote.Dpad.Left.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                    Right = remote.Dpad.Right.IsPressed ? ButtonState.Pressed : ButtonState.Released;
                }
            }
            var state = new GamePadState(
                new GamePadThumbSticks(leftThumbStickPosition, rightThumbStickPosition, leftDeadZoneMode, rightDeadZoneMode),
                new GamePadTriggers(leftTriggerValue, rightTriggerValue),
                new GamePadButtons(buttons),
                new GamePadDPad (Up, Down, Left, Right));
            state.IsConnected = connected;
            return state;
        }

        private static bool PlatformSetVibration(int index, float leftMotor, float rightMotor, float leftTrigger, float rightTrigger)
        {
            return false;
        }

        private static GamePadCapabilities GetCapabilities(GCController controller)
        {
            //All iOS controllers have these basics
            var capabilities = new GamePadCapabilities()
                {
                    IsConnected = false,
                    GamePadType = GamePadType.GamePad,
                };
            if (controller.ExtendedGamepad != null)
            {
                capabilities.IsConnected = true;
                capabilities.HasAButton = true;
                capabilities.HasBButton = true;
                capabilities.HasXButton = true;
                capabilities.HasYButton = true;
                capabilities.HasBackButton = controller.ExtendedGamepad.ButtonOptions != null;
                capabilities.HasStartButton = true;
                capabilities.HasLeftStickButton = controller.ExtendedGamepad.LeftThumbstickButton != null;
                capabilities.HasRightStickButton = controller.ExtendedGamepad.RightThumbstickButton != null;
                capabilities.HasDPadUpButton = true;
                capabilities.HasDPadDownButton = true;
                capabilities.HasDPadLeftButton = true;
                capabilities.HasDPadRightButton = true;
                capabilities.HasLeftShoulderButton = true;
                capabilities.HasRightShoulderButton = true;
                capabilities.HasLeftTrigger = true;
                capabilities.HasRightTrigger = true;
                capabilities.HasLeftXThumbStick = true;
                capabilities.HasLeftYThumbStick = true;
                capabilities.HasRightXThumbStick = true;
                capabilities.HasRightYThumbStick = true;
            }
            else if (controller.MicroGamepad == null && controller.Gamepad != null)
            {
                capabilities.IsConnected = true;
                capabilities.HasAButton = true;
                capabilities.HasBButton = true;
                capabilities.HasXButton = true;
                capabilities.HasYButton = true;
                capabilities.HasBackButton = true;
                capabilities.HasDPadUpButton = true;
                capabilities.HasDPadDownButton = true;
                capabilities.HasDPadLeftButton = true;
                capabilities.HasDPadRightButton = true;
                capabilities.HasLeftShoulderButton = true;
                capabilities.HasRightShoulderButton = true;
            }
            else if (controller.MicroGamepad != null)
            {
                capabilities.IsConnected = true;
                capabilities.HasAButton = true;
                capabilities.HasXButton = true;
                capabilities.HasBackButton = true;
                capabilities.HasDPadUpButton = true;
                capabilities.HasDPadDownButton = true;
                capabilities.HasDPadLeftButton = true;
                capabilities.HasDPadRightButton = true;
            }
            return capabilities;
        }


    }
}
