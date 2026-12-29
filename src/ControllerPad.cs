using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using Valve.VR;

namespace OlliVR
{
    /// <summary>
    /// The VR controllers as a gamepad: SteamVR Input actions (input/actions.json, rebindable in SteamVR) are fed to
    /// a virtual gamepad in Unity's Input System, which is what the game listens to. The gamepad appears at the
    /// first press, so playing with a real one is not affected.
    /// </summary>
    internal static unsafe class ControllerPad
    {
        // GamepadState: buttons, left stick, right stick, triggers.
        [StructLayout(LayoutKind.Sequential, Pack = 4)]
        struct Pad { public uint Buttons; public float Lx, Ly, Rx, Ry, Lt, Rt; }

        // Action name and its bit in GamepadState.buttons (GamepadButton).
        static readonly (string name, int bit)[] ButtonNames =
        {
            ("dpad_up", 0), ("dpad_down", 1), ("dpad_left", 2), ("dpad_right", 3), ("north", 4), ("east", 5), ("south", 6), ("west", 7),
            ("stick_left", 8), ("stick_right", 9), ("bumper_left", 10), ("bumper_right", 11), ("start", 12), ("select", 13),
        };
        static readonly ulong[] buttons = new ulong[ButtonNames.Length];
        static ulong set, moveL, moveR, trigL, trigR;
        static bool ready, failed;
        static Pad last, now;
        static InputDevice device;
        static byte* ev;
        static int stateAt, eventSize;
        static readonly VRActiveActionSet_t[] sets = new VRActiveActionSet_t[1];
        static readonly uint SetSize = (uint)Marshal.SizeOf<VRActiveActionSet_t>(), DigitalSize = (uint)Marshal.SizeOf<InputDigitalActionData_t>(),
            AnalogSize = (uint)Marshal.SizeOf<InputAnalogActionData_t>();

        static bool Init()
        {
            var dir = System.IO.Path.GetDirectoryName(typeof(Plugin).Assembly.Location) ?? "";
            var path = System.IO.Path.Combine(dir, "input", "actions.json");
            if (!System.IO.File.Exists(path)) { Plugin.L.LogWarning("VR controllers: input/actions.json not found."); return false; }
            var input = OpenVR.Input;
            if (input == null) { Plugin.L.LogWarning("VR controllers: SteamVR Input unavailable."); return false; }
            var e = input.SetActionManifestPath(path);
            if (e != EVRInputError.None) { Plugin.L.LogWarning("VR controllers: action manifest refused: " + e); return false; }
            ulong H(string n)
            {
                ulong h = 0;
                var x = input.GetActionHandle("/actions/pad/in/" + n, ref h);
                if (x != EVRInputError.None) Plugin.L.LogWarning($"VR controllers: action '{n}': {x}");
                return h;
            }
            input.GetActionSetHandle("/actions/pad", ref set);
            for (int i = 0; i < buttons.Length; i++) buttons[i] = H(ButtonNames[i].name);
            moveL = H("move_left"); moveR = H("move_right"); trigL = H("trigger_left"); trigR = H("trigger_right");
            Plugin.L.LogInfo("VR controllers: SteamVR Input ready.");
            return true;
        }

        static Vector2 Axis(ulong h)
        {
            var d = new InputAnalogActionData_t();
            return OpenVR.Input.GetAnalogActionData(h, ref d, AnalogSize, 0) == EVRInputError.None && d.bActive ? new Vector2(d.x, d.y) : Vector2.zero;
        }

        /// <summary>How far a control is pressed, 0 to 1, by its action's name; for stick_left and stick_right also where the stick is.</summary>
        public static float Control(string name, out Vector2 stick)
        {
            stick = name == "stick_left" ? new Vector2(now.Lx, now.Ly) : name == "stick_right" ? new Vector2(now.Rx, now.Ry) : Vector2.zero;
            if (name == "trigger_left") return now.Lt;
            if (name == "trigger_right") return now.Rt;
            foreach (var (n, bit) in ButtonNames)
                if (n == name) return (now.Buttons >> bit) & 1u;
            return 0f;
        }

        /// <summary>Once per frame, after SteamVR's events were polled.</summary>
        public static void Update()
        {
            if (failed || VRSession.Headless || !VRSession.Ready || !Plugin.Cfg.VRControllers.Value) return;
            try
            {
                if (!ready) { ready = Init(); if (!ready) { failed = true; return; } }
                sets[0].ulActionSet = set;
                if (OpenVR.Input.UpdateActionState(sets, SetSize) != EVRInputError.None) return;
                var p = new Pad();
                for (int i = 0; i < buttons.Length; i++)
                {
                    var d = new InputDigitalActionData_t();
                    if (OpenVR.Input.GetDigitalActionData(buttons[i], ref d, DigitalSize, 0) == EVRInputError.None && d.bActive && d.bState)
                        p.Buttons |= 1u << ButtonNames[i].bit;
                }
                var l = Axis(moveL); var r = Axis(moveR);
                p.Lx = l.x; p.Ly = l.y; p.Rx = r.x; p.Ry = r.y; p.Lt = Axis(trigL).x; p.Rt = Axis(trigR).x;
                now = p;
                bool Moved(float a, float b) => Math.Abs(a - b) > 0.004f || (a == 0f && b != 0f);
                if (p.Buttons == last.Buttons && !Moved(p.Lx, last.Lx) && !Moved(p.Ly, last.Ly) && !Moved(p.Rx, last.Rx) && !Moved(p.Ry, last.Ry)
                    && !Moved(p.Lt, last.Lt) && !Moved(p.Rt, last.Rt)) return;
                if (device == null)
                {
                    // Resting fingers do not count as playing with the VR controllers.
                    if (p.Buttons == 0 && l.sqrMagnitude < 0.09f && r.sqrMagnitude < 0.09f && p.Lt < 0.3f && p.Rt < 0.3f) return;
                    device = InputSystem.AddDevice("Gamepad", "OlliVR Controllers", null);
                    Plugin.L.LogInfo($"VR controllers: in use as gamepad '{device.name}' (id {device.deviceId}).");
                }
                last = p;
                Send(p);
            }
            catch (Exception e)
            {
                failed = true;
                Plugin.L.LogWarning("VR controllers stopped: " + e);
            }
        }

        /// <summary>
        /// Queues a state event built by hand: the generic QueueStateEvent is not compiled into the game.
        /// Header: type, size, device id, time, event id; then the state's format and the state itself.
        /// </summary>
        static void Send(in Pad p)
        {
            if (ev == null)
            {
                int formatAt = (int)Marshal.OffsetOf<StateEvent>("stateFormat");
                stateAt = formatAt + 4;
                eventSize = stateAt + sizeof(Pad);
                ev = (byte*)Marshal.AllocHGlobal(eventSize + 8);
                new Span<byte>(ev, eventSize + 8).Clear();
                *(int*)ev = FourCC('S', 'T', 'A', 'T');
                *(ushort*)(ev + 4) = (ushort)eventSize;
                *(int*)(ev + formatAt) = FourCC('G', 'P', 'A', 'D');
            }
            *(ushort*)(ev + 6) = (ushort)device.deviceId;
            *(double*)(ev + 8) = InputState.currentTime;
            *(int*)(ev + 16) = 0;
            *(Pad*)(ev + stateAt) = p;
            InputSystem.QueueEvent(new InputEventPtr((InputEvent*)ev));
        }

        static int FourCC(char a, char b, char c, char d) => (a << 24) | (b << 16) | (c << 8) | d;
    }
}
