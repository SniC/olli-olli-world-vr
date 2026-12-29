using System.Collections.Generic;
using System.Text.Json;
using Il2CppInterop.Runtime;
using UnityEngine;

namespace OlliVR
{
    /// <summary>
    /// A room built and lit in the Unity editor (unity/Assets/Editor/BuildLodge.cs, or the BuildScene test room):
    /// meshes in room space with baked (directional) lightmaps, real materials and a baked reflection probe,
    /// loaded from the ollivr_scene bundle and drawn with OlliVR/SceneLit.
    /// Room space: floor at y = 0, the seated viewer at x = z = 0, the TV wall at z = FrontZ.
    /// </summary>
    internal sealed class BakedRoom : IPropRoom
    {
        struct Part
        {
            public Mesh Mesh; public Texture Tex, Nrm, Rgh, Lightmap, LightmapDir, TvMap, FireMap;
            public Color Col; public float Rough, Spec, Cutoff; public bool Unlit;
        }

        readonly List<Part> parts = new();
        Material mat;
        Cubemap probe;
        Vector4 probePos, probeMin, probeMax;
        public float FrontZ { get; private set; }
        public bool Ready => mat != null && parts.Count > 0;
        /// <summary>Tags of procedural pieces the baked room replaces (their flames and glows are not drawn).</summary>
        public readonly HashSet<string> Replaced = new();

        /// <summary>Where the mod puts the game's own skate gear (see SkateProps and BuildLodge.Skate.cs).</summary>
        public struct Prop
        {
            public string Name, Kind; public string[] Keys;
            public Vector3 Pos; public Quaternion Rot; public float Size, W, H;
            public Vector4[] Sh;   // light probe, ShadeSH9 form (SHAr, SHAg, SHAb, SHBr, SHBg, SHBb, SHC)
        }
        public readonly List<Prop> Props = new();
        public List<Prop> PropSlots => Props;

        static readonly int IdLightmap = Shader.PropertyToID("_Lightmap"), IdLightmapDir = Shader.PropertyToID("_LightmapDir"),
            IdHasDir = Shader.PropertyToID("_HasDir"), IdProbe = Shader.PropertyToID("_Probe"),
            IdProbePos = Shader.PropertyToID("_ProbePos"), IdProbeMin = Shader.PropertyToID("_ProbeMin"), IdProbeMax = Shader.PropertyToID("_ProbeMax"),
            IdEye = Shader.PropertyToID("_OlliEye"), IdRough = Shader.PropertyToID("_Roughness"), IdSpec = Shader.PropertyToID("_Specular"),
            IdColor = Shader.PropertyToID("_Color"), IdGamma = Shader.PropertyToID("_GammaSpace"), IdExposure = Shader.PropertyToID("_Exposure"),
            IdBump = Shader.PropertyToID("_BumpMap"), IdBumpScale = Shader.PropertyToID("_BumpScale"), IdRoughMap = Shader.PropertyToID("_RoughMap"),
            IdUnlit = Shader.PropertyToID("_Unlit"), IdHasRough = Shader.PropertyToID("_HasRough"), IdDebug = Shader.PropertyToID("_Debug");

        public bool Load(AssetBundle shaderBundle)
        {
            try
            {
                var dir = System.IO.Path.GetDirectoryName(typeof(Plugin).Assembly.Location) ?? "";
                var path = System.IO.Path.Combine(dir, "ollivr_scene");
                if (shaderBundle == null || !System.IO.File.Exists(path)) { Plugin.L.LogInfo("Baked room: bundle or shader not available."); return false; }
                var shader = shaderBundle.LoadAsset("Assets/Shaders/SceneLit.shader", Il2CppType.Of<Shader>())?.TryCast<Shader>();
                if (shader == null || !shader.isSupported) { Plugin.L.LogWarning("Baked room: SceneLit shader missing or unsupported."); return false; }

                var bundle = AssetBundle.LoadFromFile(path);
                if (bundle == null) { Plugin.L.LogWarning("Baked room: bundle failed to load."); return false; }
                T Get<T>(string name) where T : Object
                    => string.IsNullOrEmpty(name) ? null : bundle.LoadAsset(name, Il2CppType.Of<T>())?.TryCast<T>();
                var json = Get<TextAsset>("room_scene");
                if (json == null) { Plugin.L.LogWarning("Baked room: room_scene.json missing."); return false; }

                using var doc = JsonDocument.Parse(json.text);
                var root = doc.RootElement;
                float F(JsonElement e, string k, float def = 0f) => e.TryGetProperty(k, out var x) ? x.GetSingle() : def;
                string S(JsonElement e, string k) => e.TryGetProperty(k, out var x) ? x.GetString() : null;
                bool B(JsonElement e, string k) => e.TryGetProperty(k, out var x) && x.GetBoolean();
                List<Texture2D> Textures(string key)
                {
                    var l = new List<Texture2D>();
                    if (root.TryGetProperty(key, out var arr)) foreach (var t in arr.EnumerateArray()) l.Add(Get<Texture2D>(t.GetString()));
                    return l;
                }
                FrontZ = F(root, "frontZ");
                var lightmaps = Textures("lightmaps");
                var lightmapDirs = Textures("lightmapDirs");
                var tvMaps = Textures("tvmaps");
                var fireMaps = Textures("firemaps");
                if (root.TryGetProperty("replaced", out var rep)) foreach (var t in rep.EnumerateArray()) Replaced.Add(t.GetString());
                var probeName = S(root, "probe");
                if (!string.IsNullOrEmpty(probeName))
                {
                    probe = Get<Cubemap>(probeName);
                    var c = new Vector3(F(root, "probeCx"), F(root, "probeCy"), F(root, "probeCz"));
                    var s = new Vector3(F(root, "probeSx"), F(root, "probeSy"), F(root, "probeSz")) * 0.5f;
                    probePos = new Vector4(c.x, c.y, c.z, 1);
                    probeMin = new Vector4(c.x - s.x, c.y - s.y, c.z - s.z, 1);
                    probeMax = new Vector4(c.x + s.x, c.y + s.y, c.z + s.z, 1);
                }
                var texCache = new Dictionary<string, Texture2D>();
                Texture2D Tex(string name)
                {
                    if (string.IsNullOrEmpty(name)) return null;
                    if (!texCache.TryGetValue(name, out var t)) texCache[name] = t = Get<Texture2D>(name);
                    return t;
                }
                foreach (var p in root.GetProperty("parts").EnumerateArray())
                {
                    var mesh = Get<Mesh>(S(p, "mesh"));
                    if (mesh == null) continue;
                    int li = p.TryGetProperty("lightmap", out var lie) ? lie.GetInt32() : -1;
                    parts.Add(new Part
                    {
                        Mesh = mesh,
                        Tex = Tex(S(p, "tex")), Nrm = Tex(S(p, "nrm")), Rgh = Tex(S(p, "rgh")),
                        Lightmap = li >= 0 && li < lightmaps.Count ? lightmaps[li] : null,
                        LightmapDir = li >= 0 && li < lightmapDirs.Count ? lightmapDirs[li] : null,
                        TvMap = li >= 0 && li < tvMaps.Count ? tvMaps[li] : null,
                        FireMap = li >= 0 && li < fireMaps.Count ? fireMaps[li] : null,
                        Col = new Color(F(p, "r", 1f), F(p, "g", 1f), F(p, "b", 1f), 1f),
                        Rough = F(p, "rough", 0.6f), Spec = F(p, "spec", 0.4f), Cutoff = F(p, "cutoff"), Unlit = B(p, "unlit"),
                    });
                }
                if (root.TryGetProperty("props", out var props))
                    foreach (var p in props.EnumerateArray())
                    {
                        var keys = new List<string>();
                        if (p.TryGetProperty("keys", out var ks)) foreach (var k in ks.EnumerateArray()) keys.Add(k.GetString());
                        var sh = new Vector4[7];
                        if (p.TryGetProperty("sh", out var she))
                        {
                            var f = new List<float>();
                            foreach (var x in she.EnumerateArray()) f.Add(x.GetSingle());
                            for (int i = 0; i < 7 && 4 * i + 3 < f.Count; i++) sh[i] = new Vector4(f[4 * i], f[4 * i + 1], f[4 * i + 2], f[4 * i + 3]);
                        }
                        Props.Add(new Prop
                        {
                            Name = S(p, "name"), Kind = S(p, "kind"), Keys = keys.ToArray(),
                            Pos = new Vector3(F(p, "px"), F(p, "py"), F(p, "pz")),
                            Rot = new Quaternion(F(p, "rx"), F(p, "ry"), F(p, "rz"), F(p, "rw", 1f)),
                            Size = F(p, "size"), W = F(p, "w"), H = F(p, "h"), Sh = sh,
                        });
                    }
                mat = new Material(shader) { hideFlags = HideFlags.HideAndDontSave };
                Object.DontDestroyOnLoad(mat);
                Plugin.L.LogInfo($"Baked room loaded: {parts.Count} parts, {lightmaps.Count} lightmap(s), {texCache.Count} textures, " +
                                 $"{Props.Count} props, probe {(probe != null ? probe.width + " px" : "none")}, replaces [{string.Join(", ", Replaced)}].");
                return Ready;
            }
            catch (System.Exception e)
            {
                Plugin.L.LogWarning("Baked room load failed: " + e);
                return false;
            }
        }

        /// <summary>Draws the room; model maps room space to the eye's world (GL.modelview must hold the view).</summary>
        /// <summary>Live light on top of the bake, in baked-room space (see SceneLit).</summary>
        public struct Live
        {
            public Vector3 TvCentre; public Vector2 TvHalf; public Texture Glow, TvAvg; public float GlowGain, TvGain, GlowFalloff;
            public Vector3 FirePos; public float FireRadius; public Color FireCol; public float Flicker;
            public float TvMapGain, FireMapScale;   // for the baked TV-only and fire-only light maps
        }

        static readonly int IdGlowTex = Shader.PropertyToID("_GlowTex"), IdTvAvg = Shader.PropertyToID("_TvAvgTex"),
            IdTvCentre = Shader.PropertyToID("_TvCentre"), IdTvHalf = Shader.PropertyToID("_TvHalf"), IdGlowGain = Shader.PropertyToID("_GlowGain"),
            IdTvGain = Shader.PropertyToID("_TvGain"), IdGlowFalloff = Shader.PropertyToID("_GlowFalloff"),
            IdFirePos = Shader.PropertyToID("_FirePos"), IdFireCol = Shader.PropertyToID("_FireCol"),
            IdTvMap = Shader.PropertyToID("_TvMap"), IdFireMap = Shader.PropertyToID("_FireMap"), IdHasLiveMaps = Shader.PropertyToID("_HasLiveMaps"),
            IdTvMapGain = Shader.PropertyToID("_TvMapGain"), IdFireMapScale = Shader.PropertyToID("_FireMapScale");

        static readonly int IdFlatLight = Shader.PropertyToID("_FlatLight");

        /// <summary>
        /// A piece without a lightmap (the game's skateboard), already in baked-room space: lit by a flat light
        /// plus the live TV and fire light. Call right after Draw (it reuses the room's settings).
        /// </summary>
        public void DrawPiece(Mesh mesh, Texture tex, Matrix4x4 model, Color flatLight)
        {
            mat.mainTexture = tex;
            mat.SetTexture(IdBump, null);
            mat.SetFloat(IdBumpScale, 0f);
            mat.SetFloat(IdHasRough, 0f);
            mat.SetFloat(IdHasDir, 0f);
            mat.SetFloat(IdHasLiveMaps, 0f);
            mat.SetFloat(IdUnlit, 0f);
            mat.SetColor(IdColor, Color.white);
            mat.SetFloat(IdRough, 0.5f);
            mat.SetFloat(IdSpec, 0.3f);
            mat.SetVector(IdFlatLight, new Vector4(flatLight.r, flatLight.g, flatLight.b, 1f));
            mat.SetPass(0);
            Graphics.DrawMeshNow(mesh, model);
            mat.SetVector(IdFlatLight, Vector4.zero);
        }

        static readonly int IdCutoff = Shader.PropertyToID("_Cutoff");
        static readonly int[] IdSh =
        {
            Shader.PropertyToID("_SHAr"), Shader.PropertyToID("_SHAg"), Shader.PropertyToID("_SHAb"),
            Shader.PropertyToID("_SHBr"), Shader.PropertyToID("_SHBg"), Shader.PropertyToID("_SHBb"), Shader.PropertyToID("_SHC"),
        };

        /// <summary>
        /// One of the game's pieces in a prop slot (mesh already in baked-room space), lit by the slot's baked
        /// light probe plus the live TV and fire light. cutoff > 0: alpha-tested. Call right after Draw.
        /// </summary>
        public void DrawProp(Mesh mesh, Texture tex, Matrix4x4 model, Vector4[] sh, float cutoff)
        {
            mat.mainTexture = tex;
            mat.SetTexture(IdBump, null);
            mat.SetFloat(IdBumpScale, 0f);
            mat.SetFloat(IdHasRough, 0f);
            mat.SetFloat(IdHasDir, 0f);
            mat.SetFloat(IdHasLiveMaps, 0f);
            mat.SetFloat(IdUnlit, 0f);
            mat.SetColor(IdColor, Color.white);
            mat.SetFloat(IdRough, 0.55f);
            mat.SetFloat(IdSpec, 0.3f);
            for (int i = 0; i < 7; i++) mat.SetVector(IdSh[i], sh[i]);
            mat.SetVector(IdFlatLight, new Vector4(0, 0, 0, 2f));
            mat.SetFloat(IdCutoff, cutoff);
            mat.SetPass(0);
            Graphics.DrawMeshNow(mesh, model);
            mat.SetVector(IdFlatLight, Vector4.zero);
            mat.SetFloat(IdCutoff, 0f);
        }

        public void Draw(Matrix4x4 view, Matrix4x4 model, in Live live)
        {
            var eye = model.inverse.MultiplyPoint3x4(view.inverse.MultiplyPoint3x4(Vector3.zero));
            mat.SetVector(IdEye, new Vector4(eye.x, eye.y, eye.z, 1));
            mat.SetTexture(IdProbe, probe);
            mat.SetVector(IdProbePos, probePos);
            mat.SetVector(IdProbeMin, probeMin);
            mat.SetVector(IdProbeMax, probeMax);
            mat.SetFloat(IdGamma, QualitySettings.activeColorSpace == ColorSpace.Gamma ? 1f : 0f);
            mat.SetFloat(IdExposure, Plugin.Cfg.SceneExposure.Value);
            mat.SetFloat(IdDebug, Plugin.Cfg.SceneDebug.Value);
            mat.SetTexture(IdGlowTex, live.Glow);
            mat.SetTexture(IdTvAvg, live.TvAvg);
            mat.SetVector(IdTvCentre, live.TvCentre);
            mat.SetVector(IdTvHalf, live.TvHalf);
            mat.SetFloat(IdGlowGain, live.GlowGain);
            mat.SetFloat(IdTvGain, live.TvGain);
            mat.SetFloat(IdGlowFalloff, live.GlowFalloff);
            mat.SetVector(IdFirePos, new Vector4(live.FirePos.x, live.FirePos.y, live.FirePos.z, live.FireRadius));
            mat.SetVector(IdFireCol, new Vector4(live.FireCol.r, live.FireCol.g, live.FireCol.b, live.Flicker));
            mat.SetFloat(IdTvMapGain, live.TvMapGain);
            mat.SetFloat(IdFireMapScale, live.FireMapScale);
            foreach (var p in parts)
            {
                mat.mainTexture = p.Tex;
                mat.SetTexture(IdBump, p.Nrm);
                mat.SetFloat(IdBumpScale, p.Nrm != null ? 1f : 0f);
                mat.SetTexture(IdRoughMap, p.Rgh);
                mat.SetFloat(IdHasRough, p.Rgh != null ? 1f : 0f);
                mat.SetTexture(IdLightmap, p.Lightmap);
                mat.SetTexture(IdLightmapDir, p.LightmapDir);
                mat.SetFloat(IdHasDir, p.LightmapDir != null ? 1f : 0f);
                mat.SetTexture(IdTvMap, p.TvMap);
                mat.SetTexture(IdFireMap, p.FireMap);
                mat.SetFloat(IdHasLiveMaps, p.TvMap != null && p.FireMap != null ? 1f : 0f);
                mat.SetFloat(IdUnlit, p.Unlit ? 1f : 0f);
                mat.SetColor(IdColor, p.Col);
                mat.SetFloat(IdRough, p.Rough);
                mat.SetFloat(IdCutoff, p.Cutoff);   // leaves with alpha
                mat.SetFloat(IdSpec, p.Spec);
                mat.SetPass(0);
                Graphics.DrawMeshNow(p.Mesh, model);
            }
            mat.SetFloat(IdCutoff, 0f);
        }
    }
}
