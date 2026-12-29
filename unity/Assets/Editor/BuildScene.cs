using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Prototype of the baked-room pipeline: builds a test room, bakes lightmaps and a reflection probe with Unity's
/// GPU lightmapper, and exports it in a form the mod can draw itself (it renders outside Unity's pipelines):
///  * one mesh per part, in room space, with the lightmap UVs already scaled/offset into uv2
///  * lightmaps and the reflection cubemap re-imported as plain RGBAHalf textures (no Unity decoding needed)
///  * scene.json describing parts, textures, lightmaps and the probe box
/// Room space: floor at y = 0, the seated viewer at x = 0, z = 0, the TV wall at z = +FrontZ.
///   Unity.exe -quit -projectPath unity -executeMethod BuildScene.BakeAndBuild
/// </summary>
public static class BuildScene
{
    public const float FrontZ = 2.35f, BackZ = -2.6f, HalfW = 3.0f, Height = 2.7f;
    const string SceneDir = "Assets/Scenes";
    const string ScenePath = SceneDir + "/TestRoom.unity";
    const string SrcDir = "Assets/Generated/Src";
    public const string ExportDir = "Assets/Generated/Export";

    [MenuItem("OlliVR/Bake Test Room")]
    public static void BakeAndBuild()
    {
        if (!Bake()) { if (Application.isBatchMode) EditorApplication.Exit(1); return; }
        Export();
        BuildShaders.Build();
    }

    // ---- scene ---------------------------------------------------------------------------------------

    class PartInfo { public float Rough = 0.6f, Spec = 0.4f; public string Tex = ""; }
    static readonly Dictionary<Renderer, PartInfo> info = new Dictionary<Renderer, PartInfo>();

    static bool Bake()
    {
        Directory.CreateDirectory(SceneDir);
        RecreateDir(SrcDir);
        info.Clear();
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

        var plaster = Mat("Plaster", new Color(0.78f, 0.72f, 0.64f));
        var wood = Mat("FloorWood", Color.white, PlankTexture());
        var dark = Mat("DarkWood", new Color(0.30f, 0.18f, 0.10f));
        var fabric = Mat("Fabric", new Color(0.45f, 0.12f, 0.10f));
        var ceramic = Mat("Ceramic", new Color(0.85f, 0.85f, 0.88f));

        // Shell (boxes so every surface has thickness for clean light leaks).
        Box("Floor", new Vector3(0, -0.05f, (FrontZ + BackZ) / 2), new Vector3(2 * HalfW, 0.1f, FrontZ - BackZ), wood, 0.35f, 0.8f, "FloorWood");
        Box("Ceiling", new Vector3(0, Height + 0.05f, (FrontZ + BackZ) / 2), new Vector3(2 * HalfW, 0.1f, FrontZ - BackZ), plaster, 0.9f, 0.1f);
        Box("WallFront", new Vector3(0, Height / 2, FrontZ + 0.05f), new Vector3(2 * HalfW + 0.2f, Height, 0.1f), plaster, 0.85f, 0.15f);
        Box("WallBack", new Vector3(0, Height / 2, BackZ - 0.05f), new Vector3(2 * HalfW + 0.2f, Height, 0.1f), plaster, 0.85f, 0.15f);
        Box("WallLeft", new Vector3(-HalfW - 0.05f, Height / 2, (FrontZ + BackZ) / 2), new Vector3(0.1f, Height, FrontZ - BackZ), plaster, 0.85f, 0.15f);
        // Right wall with a window opening (z -1..0.6, y 0.9..2.0).
        float wz0 = -1.0f, wz1 = 0.6f, wy0 = 0.9f, wy1 = 2.0f;
        Box("WallRightA", new Vector3(HalfW + 0.05f, Height / 2, (BackZ + wz0) / 2), new Vector3(0.1f, Height, wz0 - BackZ), plaster, 0.85f, 0.15f);
        Box("WallRightB", new Vector3(HalfW + 0.05f, Height / 2, (wz1 + FrontZ) / 2), new Vector3(0.1f, Height, FrontZ - wz1), plaster, 0.85f, 0.15f);
        Box("WallRightLow", new Vector3(HalfW + 0.05f, wy0 / 2, (wz0 + wz1) / 2), new Vector3(0.1f, wy0, wz1 - wz0), plaster, 0.85f, 0.15f);
        Box("WallRightHigh", new Vector3(HalfW + 0.05f, (wy1 + Height) / 2, (wz0 + wz1) / 2), new Vector3(0.1f, Height - wy1, wz1 - wz0), plaster, 0.85f, 0.15f);

        // Furniture: TV cabinet, coffee table with a glossy ball, a tall cabinet and an armchair block.
        Box("TvCabinet", new Vector3(0, 0.25f, FrontZ - 0.25f), new Vector3(1.8f, 0.5f, 0.45f), dark, 0.45f, 0.5f);
        Box("Table", new Vector3(0, 0.42f, 1.05f), new Vector3(1.0f, 0.05f, 0.55f), dark, 0.3f, 0.7f);
        foreach (var x in new[] { -0.45f, 0.45f })
            foreach (var z in new[] { 0.83f, 1.27f })
                Box("Leg", new Vector3(x, 0.2f, z), new Vector3(0.05f, 0.4f, 0.05f), dark, 0.5f, 0.4f);
        Prim("Ball", PrimitiveType.Sphere, new Vector3(0.25f, 0.56f, 1.05f), Vector3.one * 0.22f, ceramic, 0.12f, 1.0f);
        Box("Cabinet", new Vector3(-HalfW + 0.3f, 1.0f, -1.2f), new Vector3(0.5f, 2.0f, 1.0f), dark, 0.5f, 0.4f);
        Box("ChairSeat", new Vector3(-1.6f, 0.25f, -1.6f), new Vector3(0.9f, 0.5f, 0.9f), fabric, 0.9f, 0.05f);
        Box("ChairBack", new Vector3(-1.6f, 0.65f, -2.0f), new Vector3(0.9f, 0.8f, 0.2f), fabric, 0.9f, 0.05f);

        // Lights (bake only): a warm lamp, a cool window, a dim warm fill near the TV.
        PointLight("Lamp", new Vector3(2.2f, 1.5f, 1.6f), new Color(1.0f, 0.68f, 0.38f), 2.2f, 6f);
        PointLight("Fill", new Vector3(-1.8f, 2.2f, 0.8f), new Color(1.0f, 0.75f, 0.5f), 0.6f, 5f);
        var win = new GameObject("Window").AddComponent<Light>();
        win.type = LightType.Area;
        win.areaSize = new Vector2(wz1 - wz0, wy1 - wy0);
        win.transform.position = new Vector3(HalfW + 0.02f, (wy0 + wy1) / 2, (wz0 + wz1) / 2);
        win.transform.rotation = Quaternion.LookRotation(Vector3.left);
        win.color = new Color(0.55f, 0.65f, 0.9f);
        win.intensity = 1.6f;
        win.lightmapBakeType = LightmapBakeType.Baked;

        RenderSettings.ambientMode = AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.02f, 0.02f, 0.025f);
        RenderSettings.skybox = null;

        var probe = new GameObject("Probe").AddComponent<ReflectionProbe>();
        probe.mode = ReflectionProbeMode.Baked;
        probe.transform.position = new Vector3(0, 1.3f, (FrontZ + BackZ) / 2);
        probe.size = new Vector3(2 * HalfW, Height, FrontZ - BackZ);
        probe.center = new Vector3(0, Height / 2 - 1.3f, 0);
        probe.boxProjection = true;
        probe.hdr = true;
        probe.resolution = 256;

        var ls = new LightingSettings
        {
            name = "OlliVR Bake",
            lightmapper = LightingSettings.Lightmapper.ProgressiveGPU,
            bakedGI = true, realtimeGI = false,
            lightmapResolution = 48, lightmapPadding = 4, lightmapMaxSize = 2048,
            directSampleCount = 64, indirectSampleCount = 512, maxBounces = 3,
            directionalityMode = LightmapsMode.NonDirectional,
            ao = true, aoMaxDistance = 0.6f,
            compressLightmaps = false,
        };
        AssetDatabase.CreateAsset(ls, SceneDir + "/OlliVRBake.lighting");
        Lightmapping.lightingSettings = ls;
        EditorSceneManager.SaveScene(scene, ScenePath);

        var sw = System.Diagnostics.Stopwatch.StartNew();
        bool ok = Lightmapping.Bake();
        Debug.Log($"OlliVR: bake {(ok ? "done" : "FAILED")} in {sw.Elapsed.TotalSeconds:0.0} s, {LightmapSettings.lightmaps.Length} lightmap(s)");
        EditorSceneManager.SaveScene(scene, ScenePath);
        return ok;
    }

    static Material Mat(string name, Color c, Texture2D tex = null)
    {
        var m = new Material(Shader.Find("Standard")) { name = name, color = c };
        if (tex != null) m.mainTexture = tex;
        m.SetFloat("_Glossiness", 0.2f);
        AssetDatabase.CreateAsset(m, $"{SrcDir}/{name}.mat");
        return m;
    }

    static GameObject Box(string name, Vector3 pos, Vector3 size, Material m, float rough, float spec, string tex = "")
        => Prim(name, PrimitiveType.Cube, pos, size, m, rough, spec, tex);

    static int meshCounter;
    static GameObject Prim(string name, PrimitiveType type, Vector3 pos, Vector3 scale, Material m, float rough, float spec, string tex = "")
    {
        var go = GameObject.CreatePrimitive(type);
        go.name = name;
        Object.DestroyImmediate(go.GetComponent<Collider>());
        go.transform.position = pos;
        go.transform.localScale = scale;
        // Own copy of the mesh with lightmap UVs (the built-in primitives' UVs overlap).
        var mf = go.GetComponent<MeshFilter>();
        var mesh = Object.Instantiate(mf.sharedMesh);
        Unwrapping.GenerateSecondaryUVSet(mesh);
        AssetDatabase.CreateAsset(mesh, $"{SrcDir}/mesh{meshCounter++}.asset");
        mf.sharedMesh = mesh;
        var r = go.GetComponent<MeshRenderer>();
        r.sharedMaterial = m;
        r.receiveGI = ReceiveGI.Lightmaps;
        GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.ContributeGI | StaticEditorFlags.ReflectionProbeStatic);
        info[r] = new PartInfo { Rough = rough, Spec = spec, Tex = tex };
        return go;
    }

    static void PointLight(string name, Vector3 pos, Color c, float intensity, float range)
    {
        var l = new GameObject(name).AddComponent<Light>();
        l.type = LightType.Point;
        l.transform.position = pos;
        l.color = c; l.intensity = intensity; l.range = range;
        l.shadows = LightShadows.Soft;
        l.shadowRadius = 0.08f;
        l.lightmapBakeType = LightmapBakeType.Baked;
    }

    static Texture2D PlankTexture()
    {
        const int S = 512;
        var t = new Texture2D(S, S, TextureFormat.RGBA32, true);
        var rnd = new System.Random(3);
        var tone = Enumerable.Range(0, 16).Select(_ => 0.8f + 0.35f * (float)rnd.NextDouble()).ToArray();
        for (int y = 0; y < S; y++)
            for (int x = 0; x < S; x++)
            {
                int plank = x / 64, seg = (y + plank * 97) / 256;
                bool gap = x % 64 < 2 || (y + plank * 97) % 256 < 2;
                float grain = 0.85f + 0.15f * Mathf.Sin(y * 0.15f + Mathf.Sin(x * 0.05f + plank) * 3f);
                float k = tone[(plank * 3 + seg) % 16] * grain * (gap ? 0.35f : 1f);
                t.SetPixel(x, y, new Color(0.55f * k, 0.36f * k, 0.22f * k));
            }
        t.Apply();
        var path = SrcDir + "/FloorWood.png";
        File.WriteAllBytes(path, t.EncodeToPNG());
        AssetDatabase.ImportAsset(path);
        return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
    }

    // ---- export --------------------------------------------------------------------------------------

    [System.Serializable] class JPart { public string mesh, tex; public float r, g, b, rough, spec; public int lightmap; }
    [System.Serializable] class JScene
    {
        public List<JPart> parts = new List<JPart>();
        public List<string> lightmaps = new List<string>();
        public string probe;
        public float probeCx, probeCy, probeCz, probeSx, probeSy, probeSz;
        public float frontZ;
    }

    static void Export()
    {
        RecreateDir(ExportDir);
        var js = new JScene { frontZ = FrontZ };

        // Lightmaps: copies re-imported as linear RGBAHalf.
        var maps = LightmapSettings.lightmaps;
        for (int i = 0; i < maps.Length; i++)
        {
            var src = AssetDatabase.GetAssetPath(maps[i].lightmapColor);
            var dst = $"{ExportDir}/room_lightmap{i}{Path.GetExtension(src)}";
            AssetDatabase.CopyAsset(src, dst);
            Reimport(dst, TextureImporterShape.Texture2D);
            js.lightmaps.Add(Path.GetFileNameWithoutExtension(dst));
        }

        var probe = Object.FindObjectOfType<ReflectionProbe>();
        if (probe != null && probe.bakedTexture != null)
        {
            var src = AssetDatabase.GetAssetPath(probe.bakedTexture);
            var dst = $"{ExportDir}/room_probe{Path.GetExtension(src)}";
            AssetDatabase.CopyAsset(src, dst);
            Reimport(dst, TextureImporterShape.TextureCube);
            js.probe = Path.GetFileNameWithoutExtension(dst);
            var c = probe.transform.position + probe.center;
            js.probeCx = c.x; js.probeCy = c.y; js.probeCz = c.z;
            js.probeSx = probe.size.x; js.probeSy = probe.size.y; js.probeSz = probe.size.z;
        }

        int n = 0;
        foreach (var kv in info)
        {
            var r = kv.Key; var pi = kv.Value;
            var src = r.GetComponent<MeshFilter>().sharedMesh;
            var l2w = r.transform.localToWorldMatrix;
            var nrm = l2w.inverse.transpose;
            var so = r.lightmapScaleOffset;
            var uv2src = src.uv2 != null && src.uv2.Length == src.vertexCount ? src.uv2 : src.uv;
            var m = new Mesh
            {
                name = $"room_part{n}",
                vertices = src.vertices.Select(v => l2w.MultiplyPoint3x4(v)).ToArray(),
                normals = src.normals.Select(v => nrm.MultiplyVector(v).normalized).ToArray(),
                uv = WorldUv(src, l2w, pi.Tex),
                uv2 = uv2src.Select(u => new Vector2(u.x * so.x + so.z, u.y * so.y + so.w)).ToArray(),
                triangles = src.triangles,
            };
            m.RecalculateBounds();
            AssetDatabase.CreateAsset(m, $"{ExportDir}/room_part{n}.asset");
            var col = r.sharedMaterial.color;
            js.parts.Add(new JPart { mesh = m.name, tex = pi.Tex, r = col.r, g = col.g, b = col.b, rough = pi.Rough, spec = pi.Spec, lightmap = r.lightmapIndex });
            n++;
        }
        // Textures used by parts go into the bundle under their own names.
        foreach (var tex in js.parts.Select(p => p.tex).Where(t => !string.IsNullOrEmpty(t)).Distinct())
            AssetDatabase.CopyAsset($"{SrcDir}/{tex}.png", $"{ExportDir}/{tex}.png");

        File.WriteAllText($"{ExportDir}/room_scene.json", JsonUtility.ToJson(js, true));
        AssetDatabase.Refresh();
        Debug.Log($"OlliVR: exported {n} parts, {js.lightmaps.Count} lightmap(s), probe {(js.probe ?? "none")}");
    }

    /// <summary>Texture UVs: world-space planar mapping (1 m tiles) for tiled textures, else the mesh's own UVs.</summary>
    static Vector2[] WorldUv(Mesh src, Matrix4x4 l2w, string tex)
    {
        if (string.IsNullOrEmpty(tex)) return src.uv;
        var v = src.vertices; var nn = src.normals; var uv = new Vector2[v.Length];
        for (int i = 0; i < v.Length; i++)
        {
            var p = l2w.MultiplyPoint3x4(v[i]); var n = l2w.MultiplyVector(nn[i]);
            float ax = Mathf.Abs(n.x), ay = Mathf.Abs(n.y), az = Mathf.Abs(n.z);
            uv[i] = ay >= ax && ay >= az ? new Vector2(p.x, p.z) : ax >= az ? new Vector2(p.z, p.y) : new Vector2(p.x, p.y);
            uv[i] *= 0.5f;   // a 512 px texture covers 2 m
        }
        return uv;
    }

    public static void Reimport(string path, TextureImporterShape shape)
    {
        var ti = (TextureImporter)AssetImporter.GetAtPath(path);
        ti.textureType = TextureImporterType.Default;
        ti.textureShape = shape;
        ti.sRGBTexture = false;
        ti.mipmapEnabled = true;
        ti.wrapMode = TextureWrapMode.Clamp;
        ti.filterMode = FilterMode.Trilinear;
        if (shape == TextureImporterShape.TextureCube)
        {
            ti.generateCubemap = TextureImporterGenerateCubemap.AutoCubemap;
            // Blur the mips like a glossy reflection, so rougher surfaces can sample lower mips.
            var s = new TextureImporterSettings();
            ti.ReadTextureSettings(s);
            s.cubemapConvolution = TextureImporterCubemapConvolution.Specular;
            ti.SetTextureSettings(s);
        }
        var ps = ti.GetPlatformTextureSettings("Standalone");
        ps.overridden = true;
        ps.format = TextureImporterFormat.RGBAHalf;
        ti.SetPlatformTextureSettings(ps);
        ti.SaveAndReimport();
    }

    public static void RecreateDir(string dir)
    {
        if (AssetDatabase.IsValidFolder(dir)) AssetDatabase.DeleteAsset(dir);
        Directory.CreateDirectory(dir);
        AssetDatabase.Refresh();
    }
}
