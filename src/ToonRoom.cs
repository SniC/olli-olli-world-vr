using System.Collections.Generic;
using System.Text.Json;
using Il2CppInterop.Runtime;
using UnityEngine;

namespace OlliVR
{
    /// <summary>A room with slots for the game's own skate gear (see SkateProps).</summary>
    internal interface IPropRoom
    {
        bool Ready { get; }
        List<BakedRoom.Prop> PropSlots { get; }
        void DrawProp(Mesh mesh, Texture tex, Matrix4x4 model, Vector4[] light, float cutoff);
    }

    /// <summary>
    /// The beach shack in the look of OlliOlli World: built and baked in Blender (blender/), packed by Unity
    /// (unity/Assets/Editor/BuildToon.cs) into the ollivr_toon bundle and drawn with OlliVR/ToonRoom: flat colours,
    /// hard-edged baked shadows and ink lines that keep their width at any distance.
    /// Room space: floor at y = 0, the seated viewer at x = z = 0, the TV screen at (0, TvY, TvZ), eyes at 1.42.
    /// </summary>
    internal sealed class ToonRoom : IPropRoom
    {
        const float InkWidth = 0.0011f;     // metres of line per metre of distance (about 1.3 pixels)
        const float GlowGain = 0.9f, TvGain = 1.1f;
        public const float TvY = 1.275f, TvZ = 2.0f, BenchTop = 0.52f;   // the TV centre and bench the room is built around
        const int PassSurface = 0, PassInk = 1, PassProp = 2, PassPropInk = 3, PassHeld = 4, PassCutout = 5;

        struct Part { public Mesh Mesh; public bool Ink, Flat, Far; }
        readonly List<Part> parts = new();
        Material mat;
        Mesh tv;
        /// <summary>The controllers' parts (blender/controllers.py), by name: surface and ink.</summary>
        public readonly Dictionary<string, (Mesh Surface, Mesh Ink)> Held = new();
        public bool Ready => mat != null && parts.Count > 0;
        public List<BakedRoom.Prop> PropSlots { get; } = new();

        static readonly int IdMasks = Shader.PropertyToID("_Masks"), IdFlat = Shader.PropertyToID("_Flat"), IdGamma = Shader.PropertyToID("_GammaSpace"),
            IdEye = Shader.PropertyToID("_OlliEye"), IdSun = Shader.PropertyToID("_SunDir"), IdShade = Shader.PropertyToID("_Shade"),
            IdBase = Shader.PropertyToID("_Base"), IdLit = Shader.PropertyToID("_Lit"), IdTvC = Shader.PropertyToID("_TvCentre"),
            IdTvH = Shader.PropertyToID("_TvHalf"), IdGlow = Shader.PropertyToID("_GlowTex"), IdAvg = Shader.PropertyToID("_TvAvgTex"),
            IdGlowGain = Shader.PropertyToID("_GlowGain"), IdTvGain = Shader.PropertyToID("_TvGain"), IdPropTone = Shader.PropertyToID("_PropTone"),
            IdCutoff = Shader.PropertyToID("_Cutoff"), IdInkCol = Shader.PropertyToID("_InkCol"), IdInkScale = Shader.PropertyToID("_InkScale"),
            IdInkMin = Shader.PropertyToID("_InkMin"), IdInkMax = Shader.PropertyToID("_InkMax"),
            IdSunPart = Shader.PropertyToID("_SunPart"), IdTvPart = Shader.PropertyToID("_TvPart");
        Vector3 sun;

        public bool Load()
        {
            try
            {
                var dir = System.IO.Path.GetDirectoryName(typeof(Plugin).Assembly.Location) ?? "";
                var path = System.IO.Path.Combine(dir, "ollivr_toon");
                if (!System.IO.File.Exists(path)) { Plugin.L.LogInfo("Toon room: bundle not found."); return false; }
                var bundle = AssetBundle.LoadFromFile(path);
                if (bundle == null) { Plugin.L.LogWarning("Toon room: bundle failed to load."); return false; }
                T Get<T>(string name) where T : Object => bundle.LoadAsset(name, Il2CppType.Of<T>())?.TryCast<T>();
                var shader = Get<Shader>("Assets/Shaders/ToonRoom.shader");
                if (shader == null || !shader.isSupported) { Plugin.L.LogWarning("Toon room: shader missing or unsupported."); return false; }
                var json = Get<TextAsset>("toon_room");
                var masks = Get<Texture2D>("toon_masks");
                if (json == null || masks == null) { Plugin.L.LogWarning("Toon room: room.json or masks missing."); return false; }

                using var doc = JsonDocument.Parse(json.text);
                var root = doc.RootElement;
                Vector3 V(JsonElement e) => new(e[0].GetSingle(), e[1].GetSingle(), e[2].GetSingle());
                foreach (var p in root.GetProperty("parts").EnumerateArray())
                {
                    var file = p.GetProperty("file").GetString(); var kind = p.GetProperty("kind").GetString();
                    var mesh = Get<Mesh>("toon_" + file);
                    if (mesh == null) { Plugin.L.LogWarning($"Toon room: mesh '{file}' missing."); continue; }
                    parts.Add(new Part { Mesh = mesh, Ink = kind == "ink", Flat = kind == "flat", Far = file.StartsWith("outside") });
                }
                foreach (var s in root.GetProperty("slots").EnumerateArray())
                {
                    var keys = new List<string>();
                    foreach (var k in s.GetProperty("keys").EnumerateArray()) keys.Add(k.GetString());
                    var q = s.GetProperty("rot");
                    PropSlots.Add(new BakedRoom.Prop
                    {
                        Name = s.GetProperty("name").GetString(), Kind = s.GetProperty("kind").GetString(), Keys = keys.ToArray(),
                        Pos = V(s.GetProperty("pos")), Rot = new Quaternion(q[0].GetSingle(), q[1].GetSingle(), q[2].GetSingle(), q[3].GetSingle()),
                        Size = s.GetProperty("size").GetSingle(), W = s.GetProperty("w").GetSingle(), H = s.GetProperty("h").GetSingle(),
                        Sh = new[] { new Vector4(s.GetProperty("tone").GetSingle(), 0, 0, 0) },   // here only: 1 = in the light, 0 = in shadow
                    });
                }
                foreach (var name in ToonHands.PartNames)
                {
                    var surface = Get<Mesh>("toon_ctl_" + name); var ink = Get<Mesh>("toon_ctl_" + name + "_ink");
                    if (surface != null && ink != null) Held[name] = (surface, ink);
                }
                mat = new Material(shader) { hideFlags = HideFlags.HideAndDontSave };
                Object.DontDestroyOnLoad(mat);
                mat.SetTexture(IdMasks, masks);
                sun = V(root.GetProperty("sun"));
                mat.SetVector(IdSun, sun);
                mat.SetVector(IdShade, V(root.GetProperty("shade")));
                mat.SetVector(IdBase, V(root.GetProperty("base")));
                mat.SetVector(IdLit, V(root.GetProperty("lit")));
                mat.SetVector(IdInkCol, new Vector4(0.022f, 0.010f, 0.022f, 1f));
                mat.SetFloat(IdGamma, QualitySettings.activeColorSpace == ColorSpace.Gamma ? 1f : 0f);
                Plugin.L.LogInfo($"Toon room loaded: {parts.Count} parts, masks {masks.width} px, {PropSlots.Count} props, {Held.Count} controller parts, {QualitySettings.activeColorSpace} colour space.");
                return Ready;
            }
            catch (System.Exception e)
            {
                Plugin.L.LogWarning("Toon room load failed: " + e);
                parts.Clear();
                return false;
            }
        }

        /// <summary>The TV around the current screen, in room space: a chunky frame and a foot down to the bench.</summary>
        public void BuildTv(Vector3 c, Vector2 half)
        {
            if (!Ready) return;
            var v = new List<Vector3>(); var col = new List<Color>(); var tri = new List<int>();
            void Box(Vector3 mn, Vector3 mx, Color k)
            {
                // Four corners per side; the top catches a little light, the sides and underside are darker.
                void Side(Vector3 a, Vector3 b, Vector3 d, Vector3 e, float t)
                {
                    int i = v.Count;
                    v.Add(a); v.Add(b); v.Add(d); v.Add(e);
                    var kk = new Color(k.r * t, k.g * t, k.b * t, 1f);
                    for (int j = 0; j < 4; j++) col.Add(kk);
                    tri.Add(i); tri.Add(i + 1); tri.Add(i + 2); tri.Add(i); tri.Add(i + 2); tri.Add(i + 3);
                }
                Vector3 P(int x, int y, int z) => new(x == 0 ? mn.x : mx.x, y == 0 ? mn.y : mx.y, z == 0 ? mn.z : mx.z);
                Side(P(0, 0, 0), P(0, 1, 0), P(1, 1, 0), P(1, 0, 0), 1f);
                Side(P(1, 0, 1), P(1, 1, 1), P(0, 1, 1), P(0, 0, 1), 0.6f);
                Side(P(0, 0, 1), P(0, 1, 1), P(0, 1, 0), P(0, 0, 0), 0.6f);
                Side(P(1, 0, 0), P(1, 1, 0), P(1, 1, 1), P(1, 0, 1), 0.6f);
                Side(P(0, 1, 0), P(0, 1, 1), P(1, 1, 1), P(1, 1, 0), 1.6f);
                Side(P(0, 0, 1), P(0, 0, 0), P(1, 0, 0), P(1, 0, 1), 0.5f);
            }
            var dark = new Color(0.033f, 0.021f, 0.042f);   // the palette's 'dark', linear
            const float B = 0.06f;
            float x0 = c.x - half.x, x1 = c.x + half.x, y0 = c.y - half.y, y1 = c.y + half.y;
            Box(new Vector3(x0 - B, y0 - B, c.z + 0.006f), new Vector3(x1 + B, y1 + B, c.z + 0.08f), dark);
            // A raised rim round the picture.
            const float R = 0.012f;
            Box(new Vector3(x0 - B, y1, c.z - R), new Vector3(x1 + B, y1 + B, c.z + 0.006f), dark);
            Box(new Vector3(x0 - B, y0 - B, c.z - R), new Vector3(x1 + B, y0, c.z + 0.006f), dark);
            Box(new Vector3(x0 - B, y0, c.z - R), new Vector3(x0, y1, c.z + 0.006f), dark);
            Box(new Vector3(x1, y0, c.z - R), new Vector3(x1 + B, y1, c.z + 0.006f), dark);
            if (y0 - B > BenchTop)
                Box(new Vector3(c.x - 0.25f, BenchTop, c.z + 0.02f), new Vector3(c.x + 0.25f, y0 - B, c.z + 0.12f), dark);
            if (tv == null)
            {
                tv = new Mesh { name = "OlliVR_ToonTv", hideFlags = HideFlags.HideAndDontSave };
                Object.DontDestroyOnLoad(tv);
            }
            tv.Clear();
            tv.vertices = v.ToArray(); tv.colors = col.ToArray(); tv.triangles = tri.ToArray();
            tv.RecalculateNormals(); tv.RecalculateBounds();
        }

        /// <summary>Draws the room; model maps room space to the eye's world (GL.modelview must hold the view).</summary>
        public void Draw(Matrix4x4 view, Matrix4x4 model, Vector3 tvCentre, Vector2 tvHalf, Texture glow, Texture tvAvg, float glowStrength)
        {
            var eye = model.inverse.MultiplyPoint3x4(view.inverse.MultiplyPoint3x4(Vector3.zero));
            mat.SetVector(IdEye, new Vector4(eye.x, eye.y, eye.z, 1));
            mat.SetVector(IdTvC, tvCentre);
            mat.SetVector(IdTvH, tvHalf);
            mat.SetTexture(IdGlow, glow);
            mat.SetTexture(IdAvg, tvAvg);
            mat.SetFloat(IdGlowGain, glowStrength * GlowGain);
            mat.SetFloat(IdTvGain, glowStrength * TvGain);
            // Near things first: the view outside is mostly behind the walls.
            for (int far = 0; far < 2; far++)
                foreach (var p in parts)
                {
                    if (p.Far != (far == 1)) continue;
                    mat.SetFloat(IdFlat, p.Flat ? 1f : 0f);
                    if (p.Ink) SetInk(p.Far);
                    mat.SetPass(p.Ink ? PassInk : PassSurface);
                    Graphics.DrawMeshNow(p.Mesh, model);
                }
            if (tv != null)
            {
                mat.SetFloat(IdFlat, 1f);
                mat.SetPass(PassSurface);
                Graphics.DrawMeshNow(tv, model);
            }
            SetInk(false);
        }

        /// <summary>A part of something in your hands; m maps it to the eye's world. Call after Draw (it sets the TV's light).</summary>
        public void DrawHeld((Mesh Surface, Mesh Ink) part, Matrix4x4 view, Matrix4x4 m, Quaternion roomRot)
        {
            SetHeld(view, m);
            var inv = m.inverse;
            mat.SetVector(IdSunPart, inv.MultiplyVector(roomRot * sun).normalized);
            var tvDir = inv.MultiplyVector(roomRot * Vector3.forward).normalized;
            mat.SetVector(IdTvPart, new Vector4(tvDir.x, tvDir.y, tvDir.z, 0.2f));   // w: the share of the view the TV fills from the seat
            mat.SetPass(PassHeld);
            Graphics.DrawMeshNow(part.Surface, m);
            mat.SetPass(PassInk);
            Graphics.DrawMeshNow(part.Ink, m);
        }

        /// <summary>Clears the picture's alpha where the part covers it.</summary>
        public void CutHeld((Mesh Surface, Mesh Ink) part, Matrix4x4 view, Matrix4x4 m)
        {
            SetHeld(view, m);
            mat.SetPass(PassCutout);
            Graphics.DrawMeshNow(part.Ink, m);
        }

        void SetHeld(Matrix4x4 view, Matrix4x4 m)
        {
            var eye = (view * m).inverse.MultiplyPoint3x4(Vector3.zero);
            mat.SetVector(IdEye, new Vector4(eye.x, eye.y, eye.z, 1));
            mat.SetFloat(IdInkScale, InkWidth); mat.SetFloat(IdInkMin, 0.0003f); mat.SetFloat(IdInkMax, 0.006f);
        }

        void SetInk(bool far)
        {
            mat.SetFloat(IdInkScale, far ? InkWidth * 0.8f : InkWidth);
            mat.SetFloat(IdInkMin, far ? 0f : 0.0012f);
            mat.SetFloat(IdInkMax, far ? 1000f : 0.006f);
        }

        /// <summary>One of the game's pieces, already in room space. Call after Draw. Cut-outs and pictures get no outline.</summary>
        public void DrawProp(Mesh mesh, Texture tex, Matrix4x4 model, Vector4[] light, float cutoff)
        {
            mat.mainTexture = tex;
            mat.SetFloat(IdPropTone, light[0].x);
            mat.SetFloat(IdCutoff, cutoff);
            mat.SetPass(PassProp);
            Graphics.DrawMeshNow(mesh, model);
            if (cutoff > 0f || mesh.vertexCount <= 4) return;
            mat.SetPass(PassPropInk);
            Graphics.DrawMeshNow(mesh, model);
        }
    }
}
