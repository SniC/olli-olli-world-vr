using System;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;
using UnityEngine;
using Valve.VR;

namespace OlliVR
{
    /// <summary>
    /// Your VR controllers in the beach shack: cartoon models of our own (blender/controllers.py) that follow the real ones.
    /// SteamVR reports where each part of the real controller is (sticks, buttons, triggers), whatever the buttons are
    /// bound to; our parts are laid out the same way, so they take over those movements. Which model belongs to which
    /// controller, and how its parts move, comes with the models (ctl.json in the bundle).
    /// </summary>
    internal sealed class ToonHands
    {
        static readonly string[] Sides = { "left", "right" };
        static readonly ETrackedControllerRole[] Roles = { ETrackedControllerRole.LeftHand, ETrackedControllerRole.RightHand };

        /// <summary>One part of a controller, named as SteamVR names it, and how it moves.</summary>
        sealed class Part
        {
            public string Name, Mesh;
            /// <summary>Follow: the real movement times this. A real button travels about a millimetre, which is hard to see.</summary>
            public float Follow;
            /// <summary>Or a press of our own, for as far as the real one is pressed: from its rest position by Full metres, or by Angle degrees.</summary>
            public Vector3 Rest, Move;
            public float Full, Angle;
            /// <summary>
            /// Or, for controllers whose parts SteamVR could not tell us about: by this control of the virtual gamepad. A stick tilts
            /// Angle degrees about Pivot (Normal is up, Ahead is away from you), a trigger turns about Axis, a button goes by Move.
            /// </summary>
            public string Input;
            public Vector3 Pivot, Normal, Ahead, Axis;
        }

        sealed class Model
        {
            public string Name;
            /// <summary>What the SteamVR render models of these controllers have in their names.</summary>
            public string[] Matches;
            /// <summary>SteamVR's controller types, for when a driver shows another controller's model.</summary>
            public string[] Types;
            /// <summary>SteamVR's render model for each hand, to ask where the parts are.</summary>
            public string[] Render;
            public Part[][] Parts;
        }
        static readonly List<Model> models = new();

        /// <summary>Reads which models there are. The gaps under the buttons are made for the movements in here.</summary>
        public static void Load(string json)
        {
            models.Clear();
            if (string.IsNullOrEmpty(json)) { Plugin.L.LogWarning("Controllers in the room: ctl.json missing from the bundle."); return; }
            using var doc = JsonDocument.Parse(json);
            static Vector3 V(JsonElement e) => new(e[0].GetSingle(), e[1].GetSingle(), e[2].GetSingle());
            static string[] Strings(JsonElement e)
            {
                var r = new string[e.GetArrayLength()];
                for (int i = 0; i < r.Length; i++) r[i] = e[i].GetString();
                return r;
            }
            foreach (var c in doc.RootElement.GetProperty("controllers").EnumerateArray())
            {
                var m = new Model { Name = c.GetProperty("name").GetString(), Matches = Strings(c.GetProperty("models")), Types = Strings(c.GetProperty("types")), Render = Strings(c.GetProperty("render")), Parts = new Part[2][] };
                for (int h = 0; h < 2; h++)
                {
                    var prefix = m.Name + "_" + Sides[h] + "_";
                    var list = new List<Part> { new() { Mesh = prefix + "body" } };
                    foreach (var p in c.GetProperty(Sides[h]).EnumerateArray())
                    {
                        var part = new Part { Name = p.GetProperty("name").GetString() };
                        part.Mesh = prefix + part.Name;
                        if (p.TryGetProperty("follow", out var f)) part.Follow = f.GetSingle();
                        if (p.TryGetProperty("rest", out var r)) part.Rest = V(r);
                        if (p.TryGetProperty("full", out var u)) part.Full = u.GetSingle();
                        if (p.TryGetProperty("angle", out var a)) part.Angle = a.GetSingle();
                        if (p.TryGetProperty("move", out var v)) part.Move = V(v);
                        if (p.TryGetProperty("input", out var n)) part.Input = n.GetString();
                        if (p.TryGetProperty("pivot", out var o)) part.Pivot = V(o);
                        if (p.TryGetProperty("normal", out var u1)) part.Normal = V(u1);
                        if (p.TryGetProperty("ahead", out var w)) part.Ahead = V(w);
                        if (p.TryGetProperty("axis", out var x)) part.Axis = V(x);
                        list.Add(part);
                    }
                    m.Parts[h] = list.ToArray();
                }
                models.Add(m);
            }
        }

        /// <summary>Mesh names in the toon bundle, without their prefix.</summary>
        public static IEnumerable<string> MeshNames
        {
            get { foreach (var m in models) foreach (var side in m.Parts) foreach (var p in side) yield return p.Mesh; }
        }

        sealed class Hand
        {
            public bool Visible;
            public uint Index = OpenVR.k_unTrackedDeviceIndexInvalid;
            public string Wanted, Render;
            public ulong Source;
            public Part[] Parts;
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
            var wanted = Plugin.Cfg.ControllerModel.Value;
            if (index != h.Index || wanted != h.Wanted) Identify(h, side, index, wanted);
            if (h.Parts == null) return;
            var device = Matrix4x4.TRS(pos, rot, Vector3.one);
            var mode = new RenderModel_ControllerMode_State_t();
            for (int i = 0; i < h.Parts.Length; i++)
            {
                h.World[i] = device;
                var part = h.Parts[i];
                if (part.Input != null) { h.World[i] = device * Pressed(part); continue; }
                if (part.Follow == 0f && part.Full == 0f && part.Angle == 0f) continue;   // the body, and what does not move
                var c = new RenderModel_ComponentState_t();
                if (!OpenVR.RenderModels.GetComponentStateForDevicePath(h.Render, part.Name, h.Source, ref mode, ref c)) continue;
                VRSession.ToUnity(c.mTrackingToComponentRenderModel, out var p, out var q);
                if (part.Follow > 0f)
                    h.World[i] = device * Matrix4x4.TRS(p * part.Follow, Quaternion.SlerpUnclamped(Quaternion.identity, q, part.Follow), Vector3.one);
                else
                {
                    float pressed = part.Full > 0f ? (p - part.Rest).magnitude / part.Full : Quaternion.Angle(Quaternion.identity, q) / part.Angle;
                    h.World[i] = device * Matrix4x4.Translate(part.Move * Mathf.Clamp01(pressed));
                }
            }
            h.Visible = true;
        }

        /// <summary>Where a part is for as far as its control of the virtual gamepad is pressed.</summary>
        static Matrix4x4 Pressed(Part part)
        {
            float pressed = ControllerPad.Control(part.Input, out var stick);
            var move = Matrix4x4.Translate(part.Move * pressed);
            Quaternion turn;
            if (part.Normal != Vector3.zero)
            {
                var to = part.Ahead * stick.y + Vector3.Cross(part.Normal, part.Ahead) * stick.x;
                float tilt = Mathf.Min(1f, stick.magnitude) * part.Angle * Mathf.Deg2Rad;
                if (tilt < 1e-4f) return move;
                turn = Quaternion.FromToRotation(part.Normal, part.Normal * Mathf.Cos(tilt) + to.normalized * Mathf.Sin(tilt));
            }
            else if (part.Axis != Vector3.zero) turn = Quaternion.AngleAxis(part.Angle * pressed, part.Axis);
            else return move;
            return move * Matrix4x4.Translate(part.Pivot) * Matrix4x4.Rotate(turn) * Matrix4x4.Translate(-part.Pivot);
        }

        static void Identify(Hand h, int side, uint index, string wanted)
        {
            h.Index = index; h.Wanted = wanted;
            var err = ETrackedPropertyError.TrackedProp_Success;
            var sb = new StringBuilder(256);
            VRSession.System.GetStringTrackedDeviceProperty(index, ETrackedDeviceProperty.Prop_RenderModelName_String, sb, 256, ref err);
            // Drivers of their own name them "{driver}/rendermodels/name" or "{driver}name".
            var held = sb.ToString();
            sb.Clear();
            VRSession.System.GetStringTrackedDeviceProperty(index, ETrackedDeviceProperty.Prop_ControllerType_String, sb, 256, ref err);
            var type = sb.ToString();
            Model model = null; int best = 0;
            foreach (var m in models)
            {
                if (string.Equals(m.Name, wanted?.Trim(), StringComparison.OrdinalIgnoreCase)) { model = m; best = int.MaxValue; break; }
                foreach (var t in m.Types)
                    if (best < 1000 && string.Equals(t, type, StringComparison.OrdinalIgnoreCase)) { model = m; best = 1000; }
                // The longest match: "pico_4_ultra_controller" also has "pico".
                foreach (var s in m.Matches)
                    if (s.Length > best && held.IndexOf(s, StringComparison.OrdinalIgnoreCase) >= 0) { model = m; best = s.Length; }
            }
            // Another controller's model would not have its buttons where your fingers are: then none.
            h.Parts = model?.Parts[side];
            h.World = h.Parts == null ? null : new Matrix4x4[h.Parts.Length];
            h.Render = best == int.MaxValue ? model.Render[side] : held;
            OpenVR.Input.GetInputSourceHandle(side == 0 ? "/user/hand/left" : "/user/hand/right", ref h.Source);
            Plugin.L.LogInfo($"Controllers in the room: {Sides[side]} is '{held}' ({type}), shown as {model?.Name ?? "nothing (no model for it)"}.");
        }

        /// <summary>Draws the controllers; GL.modelview must hold the view.</summary>
        public void Draw(ToonRoom room, Matrix4x4 view, Quaternion roomRot)
        {
            foreach (var h in hands)
                if (h.Visible)
                    for (int i = 0; i < h.Parts.Length; i++)
                        if (room.Held.TryGetValue(h.Parts[i].Mesh, out var part)) room.DrawHeld(part, view, h.World[i], roomRot);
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
            try
            {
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
                            for (int i = 0; i < h.Parts.Length; i++)
                                if (room.Held.TryGetValue(h.Parts[i].Mesh, out var part)) room.CutHeld(part, view, h.World[i]);
                }
            }
            finally
            {
                GL.PopMatrix();
                RenderTexture.active = prev;
            }
        }
    }
}
