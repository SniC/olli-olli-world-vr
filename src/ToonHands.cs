using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using Valve.VR;

namespace OlliVR
{
    /// <summary>
    /// Your Steam Frame controllers in the beach shack: cartoon models of our own (blender/controllers.py) that follow the
    /// real ones. SteamVR reports where each part of the real controller is (sticks, buttons, triggers), whatever the
    /// buttons are bound to; our parts are laid out the same way, so they take over those movements directly.
    /// </summary>
    internal sealed class ToonHands
    {
        static readonly string[] Shared = { "body", "thumbstick", "button_system", "button_grip", "trigger", "bumper" };
        static readonly string[][] Parts =
        {
            Concat(Shared, "dpad", "button_view"),
            Concat(Shared, "button_menu", "button_a", "button_b", "button_x", "button_y"),
        };
        static readonly string[] Sides = { "left", "right" };
        static readonly ETrackedControllerRole[] Roles = { ETrackedControllerRole.LeftHand, ETrackedControllerRole.RightHand };

        static string[] Concat(string[] a, params string[] b)
        {
            var r = new string[a.Length + b.Length];
            a.CopyTo(r, 0); b.CopyTo(r, a.Length);
            return r;
        }

        /// <summary>Mesh names in the toon bundle, without their prefix.</summary>
        public static IEnumerable<string> PartNames
        {
            get { for (int h = 0; h < 2; h++) foreach (var p in Parts[h]) yield return Sides[h] + "_" + p; }
        }

        sealed class Hand
        {
            public bool Visible, Known;
            public uint Index = OpenVR.k_unTrackedDeviceIndexInvalid;
            public string Model;
            public ulong Source;
            public string[] Names;
            public Matrix4x4[] World;
        }
        readonly Hand[] hands = { new(), new() };
        bool failed;

        /// <summary>Once per frame, after the head pose was read.</summary>
        public void Update(bool enabled)
        {
            foreach (var h in hands) h.Visible = false;
            if (!enabled || failed || VRSession.Headless || !VRSession.Ready) return;
            try
            {
                // While SteamVR's own menu is open it shows its controllers itself.
                if (!VRSession.System.IsInputAvailable()) return;
                for (int i = 0; i < 2; i++) UpdateHand(hands[i], i);
            }
            catch (Exception e)
            {
                failed = true;
                foreach (var h in hands) h.Visible = false;
                Plugin.L.LogWarning("Controllers in the room stopped: " + e);
            }
        }

        void UpdateHand(Hand h, int side)
        {
            uint index = VRSession.System.GetTrackedDeviceIndexForControllerRole(Roles[side]);
            if (!VRSession.GetPredictedPose(index, out var pos, out var rot)) return;
            if (index != h.Index) Identify(h, side, index);
            if (!h.Known) return;
            var device = Matrix4x4.TRS(pos, rot, Vector3.one);
            var mode = new RenderModel_ControllerMode_State_t();
            for (int i = 0; i < h.Names.Length; i++)
            {
                h.World[i] = device;
                if (i == 0) continue;   // the body
                var name = Parts[side][i];
                var c = new RenderModel_ComponentState_t();
                if (!OpenVR.RenderModels.GetComponentStateForDevicePath(h.Model, name, h.Source, ref mode, ref c)) continue;
                VRSession.ToUnity(c.mTrackingToComponentRenderModel, out var p, out var q);
                float k = Gain(name);
                h.World[i] = device * Matrix4x4.TRS(p * k, Quaternion.SlerpUnclamped(Quaternion.identity, q, k), Vector3.one);
            }
            h.Visible = true;
        }

        /// <summary>
        /// How much of the real movement a part shows. A real button travels about a millimetre, which is hard to see; the
        /// grip button would vanish into the grip. The gaps under our buttons are made for exactly these numbers, so a
        /// pressed button stays visible: change them together with gain() in blender/controllers.py, which checks it.
        /// </summary>
        static float Gain(string name)
        {
            switch (name)
            {
                case "button_grip": return 0.3f;
                case "button_a": case "button_b": case "button_x": case "button_y": return 1.5f;
                case "button_view": case "button_menu": case "button_system": return 2f;
                default: return 1f;
            }
        }

        static void Identify(Hand h, int side, uint index)
        {
            h.Index = index;
            var err = ETrackedPropertyError.TrackedProp_Success;
            var sb = new StringBuilder(256);
            VRSession.System.GetStringTrackedDeviceProperty(index, ETrackedDeviceProperty.Prop_RenderModelName_String, sb, 256, ref err);
            h.Model = sb.ToString();
            // The models are laid out for the Steam Frame; on another controller nothing would be where your fingers are.
            h.Known = h.Model.Contains("frame_controller");
            OpenVR.Input.GetInputSourceHandle(side == 0 ? "/user/hand/left" : "/user/hand/right", ref h.Source);
            if (h.Names == null)
            {
                h.Names = new string[Parts[side].Length];
                for (int i = 0; i < h.Names.Length; i++) h.Names[i] = Sides[side] + "_" + Parts[side][i];
                h.World = new Matrix4x4[h.Names.Length];
            }
            Plugin.L.LogInfo($"Controllers in the room: {Sides[side]} is '{h.Model}'{(h.Known ? "" : " (no model for it: not shown)")}.");
        }

        /// <summary>Draws the controllers; GL.modelview must hold the view.</summary>
        public void Draw(ToonRoom room, Matrix4x4 view, Quaternion roomRot)
        {
            foreach (var h in hands)
                if (h.Visible)
                    for (int i = 0; i < h.Names.Length; i++)
                        if (room.Held.TryGetValue(h.Names[i], out var part)) room.DrawHeld(part, view, h.World[i], roomRot);
        }

        /// <summary>
        /// SteamVR draws the TV picture over the room, whatever is in front of it. So the picture gets holes in the shape
        /// of the controllers, seen from each eye; the controllers in the room show through.
        /// </summary>
        public void CutOut(ToonRoom room, ScreenOverlays screen, Vector3 eyeL, Vector3 eyeR)
        {
            if (!hands[0].Visible && !hands[1].Visible) return;
            float hw = screen.WidthMeters * 0.5f, hh = screen.HeightMeters * 0.5f;
            if (hw <= 0f || hh <= 0f) return;
            var toScreen = Matrix4x4.TRS(screen.Center, screen.Rotation, Vector3.one).inverse;
            var prev = RenderTexture.active;
            RenderTexture.active = screen.StereoTexture;
            GL.PushMatrix();
            for (int e = 0; e < 2; e++)
            {
                var eye = e == 0 ? eyeL : eyeR;
                float d = -eye.z;
                if (d < 0.1f) continue;   // the head is at or behind the screen
                // The screen's edges, seen from this eye, are the edges of its half of the picture.
                const float Near = 0.03f;
                float k = Near / d;
                var proj = Matrix4x4.Frustum((-hw - eye.x) * k, (hw - eye.x) * k, (-hh - eye.y) * k, (hh - eye.y) * k, Near, d);
                var view = Matrix4x4.Scale(new Vector3(1f, 1f, -1f)) * Matrix4x4.Translate(-eye) * toScreen;
                GL.Viewport(new Rect(e * screen.EyeWidth, 0, screen.EyeWidth, screen.EyeHeight));
                GL.LoadProjectionMatrix(proj);
                GL.modelview = view;
                foreach (var h in hands)
                    if (h.Visible)
                        for (int i = 0; i < h.Names.Length; i++)
                            if (room.Held.TryGetValue(h.Names[i], out var part)) room.CutHeld(part, view, h.World[i]);
            }
            GL.PopMatrix();
            RenderTexture.active = prev;
        }
    }
}
