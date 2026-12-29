using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Rebuilds the mod's procedural log cabin in the editor with real (CC0, Poly Haven) materials and models, bakes
/// its lighting and exports it for the mod (same format as BuildScene, bundle ollivr_scene).
///  1. In the game, create BepInEx\OlliVR_export.trigger and start it: the mod writes BepInEx\OlliVR_export\.
///  2. Copy that folder to unity/Import/OlliVR_export and fetch the assets (fetch-polyhaven.ps1).
///  3. Unity.exe -quit -projectPath unity -executeMethod BuildLodge.BakeAndBuild   (or menu OlliVR > Bake Lodge)
/// </summary>
public static partial class BuildLodge
{
    const string ImportDir = "Import/OlliVR_export";
    const string SceneDir = "Assets/Scenes";
    const string ScenePath = SceneDir + "/Lodge.unity";
    const string SrcDir = "Assets/Generated/LodgeSrc";
    const string PH = "Assets/PolyHaven";

    // ---- material mapping ------------------------------------------------------------------------------

    enum Tint { Raw, Normalize }
    class Surf
    {
        public string Tex;          // Poly Haven texture set, or null to use the builder's own procedural texture
        public float Tile = 1f;     // metres per texture repeat (world-mapped Poly Haven textures)
        public Tint Tint = Tint.Raw;
        public float Rough = 0.6f, Spec = 0.4f;
        public bool NoRoughMap;     // use the constant roughness (the map is too glossy for this use)
    }

    static readonly Dictionary<string, Surf> Surfaces = new Dictionary<string, Surf>
    {
        ["floor"] = new Surf { Tex = "wood_floor_worn", Tile = 1.6f, Tint = Tint.Normalize, Rough = 0.35f, Spec = 0.8f },
        ["boards"] = new Surf { Tex = "white_planks_clean", Tile = 1.4f, Tint = Tint.Raw, Rough = 0.6f, Spec = 0.3f },
        ["wood"] = new Surf { Tex = "wood_table_worn", Tile = 1.0f, Tint = Tint.Normalize, Rough = 0.45f, Spec = 0.6f },
        ["logs"] = new Surf { Tex = "wood_table_worn", Tile = 1.3f, Tint = Tint.Raw, Rough = 0.8f, Spec = 0.15f, NoRoughMap = true },   // weathered wood x the warm log tint, matte
        ["stone"] = new Surf { Tex = "stacked_stone_wall", Tile = 1.4f, Tint = Tint.Normalize, Rough = 0.75f, Spec = 0.3f },
        ["leather"] = new Surf { Tex = "brown_leather", Tile = 0.6f, Tint = Tint.Normalize, Rough = 0.4f, Spec = 0.7f },
        ["wool"] = new Surf { Tex = "knitted_fleece", Tile = 0.5f, Tint = Tint.Raw, Rough = 0.9f, Spec = 0.05f },
    };

    /// <summary>Tagged procedural pieces replaced by models: model, yaw (deg; 0 or 180 picks the facing), fit.</summary>
    static readonly Dictionary<string, (string model, float yaw, Fit fit)> Replace = new Dictionary<string, (string, float, Fit)>
    {
        ["sofa"] = ("sofa_03", 0f, Fit.Floor),
        ["coffeetable"] = ("WoodenTable_01", 0f, Fit.Floor),
        ["tvcabinet"] = ("modern_wooden_cabinet", 180f, Fit.Floor),
        ["bookshelf"] = ("wooden_bookshelf_worn", 0f, Fit.Floor),
        ["chandelier"] = ("lantern_chandelier_01", 0f, Fit.Hang),
        ["gamepad"] = ("gamepad", 28f, Fit.Floor),
        ["lantern"] = ("vintage_oil_lamp", 0f, Fit.Floor),
        ["logbasket"] = ("wicker_basket_01", 0f, Fit.Floor),
        ["blanketbasket"] = ("wicker_basket_01", 0f, Fit.Floor),
        ["painting1"] = ("fancy_picture_frame_01", 180f, Fit.Wall),
        ["painting2"] = ("fancy_picture_frame_01", 0f, Fit.Wall),
        ["sconce1"] = ("industrial_wall_sconce", 180f, Fit.WallHeight),
        ["sconce2"] = ("industrial_wall_sconce", 180f, Fit.WallHeight),
    };

    /// <summary>
    /// Tags dropped from the bake: x_* (removed), pieces the mod draws itself (the game's own board), the chair
    /// corner (rocking chair and side table) and the plant (a potted plant is placed instead, see FitModels).
    /// </summary>
    static bool Removed(string tag) => tag.StartsWith("x_") || tag == "skateboard" || tag == "armchair" || tag == "sidetable" || tag == "plant";

    [System.Serializable] class JChunk { public string file, builder, tag; public bool emissive; }
    [System.Serializable] class JLight { public string kind; public float x, y, z, r, g, b, radius, w, h; }
    [System.Serializable] class JLodge { public float frontZ, halfW, backZ, tvX, tvY, tvZ, tvHw, tvHh; public List<JChunk> chunks; public List<JLight> lights; }

    class Part
    {
        public Renderer R; public int Sub;          // baked renderer and submesh
        public Mesh Unlit;                          // or an unlit (emissive) mesh drawn as is
        public string Tex, Nrm, Rgh;                // asset paths
        public Color Col = Color.white; public float Rough = 0.6f, Spec = 0.4f;
        public float Cutoff;                        // > 0: alpha-tested (leaves)
    }
    static readonly List<Part> parts = new List<Part>();

    [MenuItem("OlliVR/Bake Lodge")]
    public static void BakeAndBuild()
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        if (!Build()) { Debug.LogError("OlliVR: lodge build failed"); if (Application.isBatchMode) EditorApplication.Exit(1); return; }
        Export();
        BuildShaders.Build();
        Debug.Log($"OlliVR: lodge done in {sw.Elapsed.TotalSeconds:0} s");
    }

    static bool Build()
    {
        var jsonPath = Path.Combine(ImportDir, "lodge.json");
        if (!File.Exists(jsonPath)) { Debug.LogError("OlliVR: no export at " + jsonPath); return false; }
        var lodge = JsonUtility.FromJson<JLodge>(File.ReadAllText(jsonPath));
        Directory.CreateDirectory(SceneDir);
        BuildScene.RecreateDir(SrcDir);
        parts.Clear();
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var std = Shader.Find("Standard");

        // Procedural textures from the game, used where no Poly Haven material replaces them.
        foreach (var png in Directory.GetFiles(ImportDir, "*.png"))
        {
            var dst = $"{SrcDir}/{Path.GetFileName(png)}";
            File.Copy(png, dst, true);
        }
        AssetDatabase.Refresh();

        // ---- the procedural geometry -------------------------------------------------------------------
        var tagBounds = new Dictionary<string, Bounds>();
        var builderTint = new Dictionary<string, Color>();
        int meshNo = 0;
        foreach (var ch in lodge.chunks)
        {
            var mesh = ReadChunk(Path.Combine(ImportDir, ch.file));
            if (!string.IsNullOrEmpty(ch.tag))
            {
                if (tagBounds.TryGetValue(ch.tag, out var tb)) { tb.Encapsulate(mesh.bounds); tagBounds[ch.tag] = tb; }
                else tagBounds[ch.tag] = mesh.bounds;
                if (Replace.ContainsKey(ch.tag) || Removed(ch.tag)) continue;
            }
            Surfaces.TryGetValue(ch.builder, out var surf);
            string procTex = File.Exists($"{SrcDir}/{ch.builder}.png") ? $"{SrcDir}/{ch.builder}.png" : null;
            if (ch.emissive || ch.builder == "sky")
            {
                AssetDatabase.CreateAsset(mesh, $"{SrcDir}/chunk{meshNo++}.asset");
                parts.Add(new Part { Unlit = mesh, Tex = procTex });
                continue;
            }
            string tex = procTex, nrm = null, rgh = null;
            float rough = 0.6f, spec = 0.3f;
            if (surf != null)
            {
                var set = $"{PH}/Textures/{surf.Tex}/{surf.Tex}";
                tex = set + "_diff_1k.jpg"; nrm = set + "_nor_gl_1k.jpg"; rgh = surf.NoRoughMap ? null : set + "_rough_1k.jpg";
                rough = surf.Rough; spec = surf.Spec;
                mesh.uv = WorldUv(mesh, 1f / surf.Tile);
                if (surf.Tint == Tint.Normalize) NormalizeTint(mesh);
            }
            Unwrapping.GenerateSecondaryUVSet(mesh);
            AssetDatabase.CreateAsset(mesh, $"{SrcDir}/chunk{meshNo++}.asset");
            var go = new GameObject($"{ch.builder}_{ch.tag}_{meshNo}");
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var r = go.AddComponent<MeshRenderer>();
            r.sharedMaterial = BakeMaterial(std, tex);
            r.receiveGI = ReceiveGI.Lightmaps;
            GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.ContributeGI | StaticEditorFlags.ReflectionProbeStatic);
            parts.Add(new Part { R = r, Tex = tex, Nrm = nrm, Rgh = rgh, Rough = rough, Spec = spec });
        }

        // ---- models in place of the tagged pieces --------------------------------------------------------
        var placed = new Dictionary<string, GameObject>();
        foreach (var kv in Replace)
        {
            if (!tagBounds.TryGetValue(kv.Key, out var target)) { Debug.LogWarning("OlliVR: no geometry tagged " + kv.Key); continue; }
            placed[kv.Key] = PlaceModel(kv.Value.model, target, kv.Value.yaw, kv.Value.fit);
        }
        FitModels(lodge, placed, tagBounds);

        // ---- small things set down on them (raycast onto the real surfaces) ----------------------------
        foreach (var key in new[] { "bookshelf", "sofa", "tvcabinet" }) if (placed.TryGetValue(key, out var g)) AddColliders(g);
        var shelfTops = new List<float>();
        if (placed.TryGetValue("bookshelf", out var shelf) && shelf != null)
        {
            // A row of books on each shelf: cast down from just under each board found, top to bottom.
            var sb = WorldBounds(shelf);
            float y = sb.max.y + 0.05f;
            for (int k = 0; k < 6; k++)
            {
                if (!Physics.Raycast(new Vector3(sb.center.x, y, sb.center.z), Vector3.down, out var hit, 3f) || hit.point.y < sb.min.y + 0.05f) break;
                shelfTops.Add(hit.point.y);
                if (k > 0 && k % 2 == 1)   // every other shelf, so it does not look stuffed
                    DropOn("book_encyclopedia_set_01", new Vector3(sb.center.x - sb.size.x * 0.12f, hit.point.y + 0.02f, sb.center.z), 0.24f, 0f);
                y = hit.point.y - 0.03f;
            }
        }
        if (placed.TryGetValue("sofa", out var sofa) && sofa != null)
        {
            // Throw pillows in the left corner (the middle is where you sit).
            var b = WorldBounds(sofa);
            DropOn("throw_pillows_01", new Vector3(b.min.x + b.size.x * 0.14f, b.max.y + 0.3f, b.center.z), 0.24f, 0f);
        }
        if (placed.TryGetValue("tvcabinet", out var cab) && cab != null)
        {
            var b = WorldBounds(cab);
            DropOn("ceramic_vase_01", new Vector3(b.min.x + 0.22f, b.max.y + 0.3f, b.center.z), 0.3f, 0f);
        }

        BuildSkate(lodge, placed, shelfTops);

        // ---- lights ----------------------------------------------------------------------------------------
        // Only the fire, the lamps (incl. sconces, candles), the TV (live) and faint moonlight light the room; the
        // chandelier hangs dark and there is no ambient fill, so corners stay dim (layered, warm, low light).
        // The garland's fairy lights barely light the stone (its halos are drawn live); a point light standing in
        // for them 24 cm in front of the chimney lit the whole face brighter than the fire.
        foreach (var l in lodge.lights.Where(l => l.kind != "chandelier" && l.kind != "garland" && l.kind != "tablelamp"))
        {
            var col = new Color(l.r, l.g, l.b);
            float peak = Mathf.Max(col.r, Mathf.Max(col.g, col.b, 1e-4f));
            var light = new GameObject("Light_" + l.kind).AddComponent<Light>();
            light.lightmapBakeType = LightmapBakeType.Baked;
            light.color = col / peak;
            light.shadows = LightShadows.Soft;
            if (l.kind == "window")
            {
                light.type = LightType.Area;
                light.areaSize = new Vector2(l.w, l.h);
                light.transform.position = new Vector3(lodge.halfW - 0.05f, l.y, l.z);
                light.transform.rotation = Quaternion.LookRotation(Vector3.left);
                light.intensity = peak * 0.35f;   // moonlight: an area light this size is bright, keep it faint
                continue;
            }
            light.type = LightType.Point;
            light.transform.position = new Vector3(l.x, l.y, l.z);
            // The mod's falloff is 1 / (1 + (d/r)^2); far from the light that is r^2 / d^2, like an inverse-square
            // light of intensity peak * r^2.
            light.intensity = peak * l.radius * l.radius * (l.kind == "fire" ? 1.0f : l.kind == "candle" ? 0.4f : 0.8f);   // candles: no hot spots on the stone
            light.range = l.radius * 5f;
            light.shadowRadius = l.kind == "fire" ? 0.2f : 0.06f;   // smaller traps the light inside the logs / lampshades
        }
        RenderSettings.ambientMode = AmbientMode.Flat;
        RenderSettings.ambientLight = Color.black;
        RenderSettings.skybox = null;

        var probe = new GameObject("Probe").AddComponent<ReflectionProbe>();
        probe.mode = ReflectionProbeMode.Baked;
        probe.transform.position = new Vector3(0, 1.3f, 0);
        probe.size = new Vector3(2 * lodge.halfW, 4f, lodge.frontZ - lodge.backZ);
        probe.center = new Vector3(0, 2f - 1.3f, (lodge.frontZ + lodge.backZ) / 2);
        probe.boxProjection = true; probe.hdr = true; probe.resolution = 256;

        var ls = new LightingSettings
        {
            name = "OlliVR Lodge",
            lightmapper = LightingSettings.Lightmapper.ProgressiveGPU,
            bakedGI = true, realtimeGI = false,
            lightmapResolution = 40, lightmapPadding = 4, lightmapMaxSize = 4096,   // ~2.5 cm texels: crisp contact shadows
            directSampleCount = 64, indirectSampleCount = 384, maxBounces = 2, indirectScale = 0.3f,   // little bounce fill: shadows stay dark
            directionalityMode = LightmapsMode.CombinedDirectional,
            ao = true, aoMaxDistance = 0.5f, aoExponentIndirect = 1.5f,   // darker contact shadows in the bounce light
            filteringMode = LightingSettings.FilterMode.Advanced,
            denoiserTypeDirect = LightingSettings.DenoiserType.OpenImage,
            denoiserTypeIndirect = LightingSettings.DenoiserType.OpenImage,
            denoiserTypeAO = LightingSettings.DenoiserType.OpenImage,
            compressLightmaps = false,
        };
        AssetDatabase.CreateAsset(ls, SceneDir + "/OlliVRLodge.lighting");
        Lightmapping.lightingSettings = ls;
        EditorSceneManager.SaveScene(scene, ScenePath);

        // Three passes with the same layout (packing depends on the geometry, not the lights):
        //  main: every light (steady fire included) -> lightmaps, directions, reflection probe
        //  tv:   only the TV screen as a white area light -> how much of the screen each texel sees, with
        //        shadows; the mod multiplies it by the screen's live colour
        //  fire: only the fire -> the mod scales it by the live flicker (shadowed, only where firelight reaches)
        var roomLights = Object.FindObjectsOfType<Light>().ToList();
        BuildScene.RecreateDir(StageDir);
        var check = parts.First(p => p.R != null).R;
        if (!BakePass("main", true)) return false;
        var layout = check.lightmapScaleOffset;

        foreach (var l in roomLights) l.enabled = false;
        var tvLight = new GameObject("Light_tv").AddComponent<Light>();
        tvLight.type = LightType.Area;
        tvLight.lightmapBakeType = LightmapBakeType.Baked;
        tvLight.shadows = LightShadows.Soft;
        tvLight.areaSize = new Vector2(2 * lodge.tvHw, 2 * lodge.tvHh);
        tvLight.transform.position = new Vector3(lodge.tvX, lodge.tvY, lodge.tvZ - 0.01f);
        tvLight.transform.rotation = Quaternion.LookRotation(Vector3.back);   // into the room
        tvLight.color = Color.white;
        tvLight.intensity = 1f;
        if (!BakePass("tv", false)) return false;

        tvLight.enabled = false;
        foreach (var l in roomLights) l.enabled = l.name == "Light_fire";
        if (!BakePass("fire", false)) return false;
        if (check.lightmapScaleOffset != layout) Debug.LogWarning("OlliVR: lightmap layout changed between passes; live light maps will not line up");
        EditorSceneManager.SaveScene(scene, ScenePath);
        return true;
    }

    const string StageDir = "Assets/Generated/LodgeMaps";

    /// <summary>Bakes and keeps copies of this pass's lightmaps (and for the main pass directions and the probe).</summary>
    static bool BakePass(string name, bool main)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        bool ok = Lightmapping.Bake();
        var maps = LightmapSettings.lightmaps;
        Debug.Log($"OlliVR: {name} bake {(ok ? "done" : "FAILED")} in {sw.Elapsed.TotalSeconds:0.0} s, {maps.Length} lightmap(s), {parts.Count} parts");
        if (!ok) return false;
        if (main) CaptureProbes();
        for (int i = 0; i < maps.Length; i++)
        {
            var src = AssetDatabase.GetAssetPath(maps[i].lightmapColor);
            AssetDatabase.CopyAsset(src, $"{StageDir}/{name}_lm{i}{Path.GetExtension(src)}");
            if (main && maps[i].lightmapDir != null)
            {
                var d = AssetDatabase.GetAssetPath(maps[i].lightmapDir);
                AssetDatabase.CopyAsset(d, $"{StageDir}/{name}_dir{i}{Path.GetExtension(d)}");
            }
        }
        var probe = Object.FindObjectOfType<ReflectionProbe>();
        if (main && probe != null && probe.bakedTexture != null)
        {
            var p = AssetDatabase.GetAssetPath(probe.bakedTexture);
            AssetDatabase.CopyAsset(p, $"{StageDir}/{name}_probe{Path.GetExtension(p)}");
        }
        AssetDatabase.Refresh();
        return true;
    }

    static string Staged(string stem) =>
        Directory.GetFiles(StageDir).Select(f => f.Replace('\\', '/')).FirstOrDefault(f => Path.GetFileNameWithoutExtension(f) == stem && !f.EndsWith(".meta"));

    static Material BakeMaterial(Shader std, string tex)
    {
        var m = new Material(std);
        if (tex != null) m.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(tex);
        m.doubleSidedGI = true;   // thin one-sided pieces (rugs, paintings, leaves, log shells): no "backface" holes
        AssetDatabase.CreateAsset(m, $"{SrcDir}/mat{matNo++}.mat");
        return m;
    }
    static int matNo;

    static Mesh ReadChunk(string path)
    {
        using (var r = new BinaryReader(File.OpenRead(path)))
        {
            int n = r.ReadInt32();
            var v = new Vector3[n]; var nn = new Vector3[n]; var uv = new Vector2[n]; var c = new Color[n];
            for (int i = 0; i < n; i++)
            {
                v[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                nn[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                uv[i] = new Vector2(r.ReadSingle(), r.ReadSingle());
                c[i] = new Color(r.ReadSingle(), r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
            }
            int ni = r.ReadInt32();
            var idx = new int[ni];
            for (int i = 0; i < ni; i++) idx[i] = r.ReadInt32();
            var m = new Mesh { indexFormat = n > 65000 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            m.vertices = v; m.normals = nn; m.uv = uv; m.colors = c; m.triangles = idx;
            m.RecalculateBounds();
            return m;
        }
    }

    /// <summary>World-space planar UVs along the dominant normal axis (textures repeat every 1/scale metres).</summary>
    static Vector2[] WorldUv(Mesh m, float scale)
    {
        var v = m.vertices; var n = m.normals; var uv = new Vector2[v.Length];
        for (int i = 0; i < v.Length; i++)
        {
            var p = v[i]; float ax = Mathf.Abs(n[i].x), ay = Mathf.Abs(n[i].y), az = Mathf.Abs(n[i].z);
            uv[i] = (ay >= ax && ay >= az ? new Vector2(p.x, p.z) : ax >= az ? new Vector2(p.z, p.y) : new Vector2(p.x, p.y)) * scale;
        }
        return uv;
    }

    /// <summary>Keeps only the variation in the procedural tint (the photo texture brings its own colour).</summary>
    static void NormalizeTint(Mesh m)
    {
        var c = m.colors;
        if (c.Length == 0) return;
        float sr = 0, sg = 0, sb = 0;
        foreach (var k in c) { sr += k.r; sg += k.g; sb += k.b; }
        float avg = Mathf.Max(1e-3f, (sr + sg + sb) / (3f * c.Length));
        for (int i = 0; i < c.Length; i++)
        {
            float l = (c[i].r + c[i].g + c[i].b) / 3f / avg;
            l = Mathf.Clamp(l, 0.6f, 1.4f);
            c[i] = new Color(l, l, l, c[i].a);
        }
        m.colors = c;
    }

    /// <summary>Models that ship several variants side by side; only the largest one is used.</summary>
    static readonly HashSet<string> SingleVariant = new HashSet<string> { "calathea_orbifolia_01" };

    static void KeepLargestChild(GameObject go)
    {
        var rs = go.GetComponentsInChildren<MeshRenderer>();
        if (rs.Length < 2) return;
        var keep = rs.OrderByDescending(r => r.bounds.size.sqrMagnitude).First();
        foreach (var r in rs) if (r != keep) Object.DestroyImmediate(r.gameObject);
    }

    enum Fit { Floor, Hang, Wall, FloorHeight, WallHeight }   // *Height: scale to the piece's height, not its footprint

    static GameObject Instantiate(string model)
    {
        var fbx = Directory.GetFiles($"{PH}/Models/{model}", "*.fbx").FirstOrDefault();
        if (fbx == null) { Debug.LogWarning("OlliVR: model missing " + model); return null; }
        fbx = fbx.Replace('\\', '/');
        var imp = (ModelImporter)AssetImporter.GetAtPath(fbx);
        if (!imp.generateSecondaryUV) { imp.generateSecondaryUV = true; imp.SaveAndReimport(); }
        var go = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(fbx));
        go.name = model;
        if (SingleVariant.Contains(model)) KeepLargestChild(go);
        return go;
    }

    static GameObject PlaceModel(string model, Bounds target, float yaw, Fit fit)
    {
        var go = Instantiate(model);
        if (go == null) return null;
        // Ignore stray geometry below the floor (hidden underlays) when fitting floor-standing pieces.
        if ((fit == Fit.Floor || fit == Fit.FloorHeight) && target.min.y < 0f) target.SetMinMax(new Vector3(target.min.x, 0f, target.min.z), target.max);
        // Keep the import rotation (Blender's Z-up), turn the model so its long side runs along the piece's long
        // side, then by the configured yaw (0 or 180) so it faces the right way.
        var baseRot = go.transform.rotation;
        var b0 = WorldBounds(go);
        bool modelLongX = b0.size.x >= b0.size.z, targetLongX = target.size.x >= target.size.z;
        float turn = modelLongX == targetLongX ? 0f : 90f;
        go.transform.rotation = Quaternion.Euler(0, yaw + turn, 0) * baseRot;
        var b = WorldBounds(go);
        float s;
        if (fit == Fit.FloorHeight || fit == Fit.WallHeight)
            s = Mathf.Max(target.size.y, fit == Fit.WallHeight ? 0.32f : 0f) / Mathf.Max(1e-3f, b.size.y);
        else if (fit == Fit.Wall)
        {
            // Wall pieces: fit width and height; the thin side stays against the wall.
            float tw = Mathf.Max(target.size.x, target.size.z), mw = Mathf.Max(b.size.x, b.size.z);
            s = Mathf.Min(tw / Mathf.Max(1e-3f, mw), target.size.y / Mathf.Max(1e-3f, b.size.y));
        }
        else
            s = Mathf.Min(target.size.x / Mathf.Max(1e-3f, b.size.x), target.size.z / Mathf.Max(1e-3f, b.size.z));
        go.transform.localScale *= s;
        b = WorldBounds(go);
        Vector3 anchor, from;
        if (fit == Fit.Hang) { anchor = new Vector3(target.center.x, target.max.y, target.center.z); from = new Vector3(b.center.x, b.max.y, b.center.z); }
        else if (fit == Fit.Wall || fit == Fit.WallHeight) { anchor = target.center; from = b.center; }
        else { anchor = new Vector3(target.center.x, target.min.y, target.center.z); from = new Vector3(b.center.x, b.min.y, b.center.z); }
        go.transform.position += anchor - from;
        Register(go, model);
        Debug.Log($"OlliVR: placed {model} (scale {s:0.00}) at {anchor}");
        return go;
    }

    /// <summary>Static for the bake, editable double-sided-GI material copies, and its parts for the export.</summary>
    static void Register(GameObject go, string model)
    {
        foreach (var r in go.GetComponentsInChildren<MeshRenderer>())
        {
            GameObjectUtility.SetStaticEditorFlags(r.gameObject, StaticEditorFlags.ContributeGI | StaticEditorFlags.ReflectionProbeStatic);
            r.receiveGI = ReceiveGI.Lightmaps;
            var mats = r.sharedMaterials;
            // FBX materials are read-only: bake with editable copies that are double-sided for GI.
            var copies = mats.Select(mm => { var c = mm != null ? new Material(mm) : new Material(Shader.Find("Standard")); c.doubleSidedGI = true; AssetDatabase.CreateAsset(c, $"{SrcDir}/mat{matNo++}.mat"); return c; }).ToArray();
            r.sharedMaterials = copies;
            for (int i = 0; i < mats.Length; i++)
            {
                var (tex, nrm, rgh) = ModelMaps(model, mats[i]);
                float cutoff = 0f;
                if (CutoutModels.Contains(model) && tex != null && AssetImporter.GetAtPath(tex) is TextureImporter ti && ti.DoesSourceTextureHaveAlpha())
                {
                    // Leaf cards: alpha-tested in the bake (shadows through the gaps) and in the mod.
                    cutoff = 0.5f;
                    var c = copies[i];
                    c.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(tex);
                    c.SetFloat("_Mode", 1f); c.SetFloat("_Cutoff", cutoff);
                    c.SetOverrideTag("RenderType", "TransparentCutout");
                    c.EnableKeyword("_ALPHATEST_ON");
                    c.renderQueue = (int)RenderQueue.AlphaTest;
                }
                parts.Add(new Part { R = r, Sub = i, Tex = tex, Nrm = nrm, Rgh = rgh, Rough = 0.6f, Spec = 0.5f, Cutoff = cutoff });
            }
        }
    }

    /// <summary>Models with alpha-tested (leaf card) materials.</summary>
    static readonly HashSet<string> CutoutModels = new HashSet<string> { "potted_plant_01" };

    /// <summary>
    /// Fits beyond the footprint: the TV cabinet and the coffee table are stretched to the procedural pieces'
    /// heights (the live TV's stand and the candle and mug on the table stand on those), the gamepad gets its real
    /// size, the bookshelf is made tall enough for its books and set against the wall, and a potted
    /// plant goes left of the cabinet.
    /// </summary>
    static void FitModels(JLodge lodge, Dictionary<string, GameObject> placed, Dictionary<string, Bounds> tagBounds)
    {
        foreach (var key in new[] { "tvcabinet", "coffeetable" })
        {
            if (!placed.TryGetValue(key, out var g) || g == null || !tagBounds.TryGetValue(key, out var tb)) continue;
            var b = WorldBounds(g);
            float f = tb.max.y / Mathf.Max(1e-3f, b.max.y);
            var pivot = new GameObject(key + "_fit");   // at the floor: scaling it stretches the model upwards only
            g.transform.SetParent(pivot.transform, true);
            pivot.transform.localScale = new Vector3(1f, f, 1f);
            Debug.Log($"OlliVR: {key} top {b.max.y:0.000} -> {tb.max.y:0.000} (x{f:0.00})");
        }
        if (placed.TryGetValue("gamepad", out var pad) && pad != null)
        {
            var b = WorldBounds(pad);
            var foot = new Vector3(b.center.x, b.min.y, b.center.z);
            pad.transform.localScale *= 0.4f / Mathf.Max(1e-3f, Mathf.Max(b.size.x, b.size.z));   // its real size: a ~15 cm controller in a 40 cm coil of cable
            b = WorldBounds(pad);
            pad.transform.position += foot - new Vector3(b.center.x, b.min.y, b.center.z);
        }
        if (placed.TryGetValue("bookshelf", out var shelf) && shelf != null)
        {
            var b = WorldBounds(shelf);
            float cx = b.center.x;
            shelf.transform.localScale *= 1.6f / Mathf.Max(1e-3f, b.size.y);   // shelves ~30 cm apart: room for the books
            b = WorldBounds(shelf);
            shelf.transform.position += new Vector3(cx - b.center.x, -b.min.y, lodge.backZ + 0.112f + 0.01f - b.min.z);
        }
        if (placed.TryGetValue("tvcabinet", out var cab) && cab != null)
        {
            var go = Instantiate("potted_plant_01");
            if (go != null)
            {
                var b = WorldBounds(go);
                go.transform.localScale *= 1.1f / Mathf.Max(1e-3f, b.size.y);
                b = WorldBounds(go);
                var cb = WorldBounds(cab);
                float x = cb.min.x - 0.06f - b.extents.x, z = lodge.frontZ - 0.04f - b.extents.z;
                go.transform.position += new Vector3(x - b.center.x, -b.min.y, z - b.center.z);
                Register(go, "potted_plant_01");
                Debug.Log($"OlliVR: potted plant at {WorldBounds(go).center}, size {WorldBounds(go).size}");
            }
        }
    }

    /// <summary>
    /// Sets a small piece (books, pillows, a vase) down on whatever surface is below 'from': the top of the hit
    /// collider. The model is scaled to the given height and turned by yaw.
    /// </summary>
    static GameObject DropOn(string model, Vector3 from, float height, float yaw)
    {
        if (!Physics.Raycast(from, Vector3.down, out var hit, 3f)) { Debug.LogWarning($"OlliVR: nothing under {from} for {model}"); return null; }
        var go = Instantiate(model);
        if (go == null) return null;
        go.transform.rotation = Quaternion.Euler(0, yaw, 0) * go.transform.rotation;
        var b = WorldBounds(go);
        go.transform.localScale *= height / Mathf.Max(1e-3f, b.size.y);
        b = WorldBounds(go);
        go.transform.position += new Vector3(hit.point.x - b.center.x, hit.point.y - b.min.y, hit.point.z - b.center.z);
        Register(go, model);
        return go;
    }

    static void AddColliders(GameObject go)
    {
        if (go == null) return;
        foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
            if (mf.GetComponent<Collider>() == null) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
    }

    /// <summary>The model's colour, normal and roughness maps, from its material or by Poly Haven's file naming.</summary>
    static (string, string, string) ModelMaps(string model, Material mat)
    {
        string dir = $"{PH}/Models/{model}/textures";
        string diff = mat != null && mat.mainTexture != null ? AssetDatabase.GetAssetPath(mat.mainTexture) : null;
        if (string.IsNullOrEmpty(diff) || !diff.Contains("_diff"))
            diff = Directory.Exists(dir) ? Directory.GetFiles(dir).Select(f => f.Replace('\\', '/')).FirstOrDefault(f => f.Contains("_diff_") && !f.Contains("_glass")) : null;
        if (diff == null) return (null, null, null);
        string stem = Path.GetFileNameWithoutExtension(diff).Replace("_diff_", "|");
        string Find(params string[] kinds)
        {
            foreach (var k in kinds)
            {
                var name = stem.Replace("|", "_" + k + "_");
                var f = Directory.GetFiles(Path.GetDirectoryName(diff)).Select(x => x.Replace('\\', '/'))
                    .FirstOrDefault(x => Path.GetFileNameWithoutExtension(x) == name);
                if (f != null) return f;
            }
            return null;
        }
        return (diff, Find("nor_gl"), Find("rough", "roughness"));
    }

    static Bounds WorldBounds(GameObject go)
    {
        var rs = go.GetComponentsInChildren<Renderer>();
        var b = rs[0].bounds;
        foreach (var r in rs) b.Encapsulate(r.bounds);
        return b;
    }

    // ---- export ----------------------------------------------------------------------------------------

    [System.Serializable] class XPart { public string mesh, tex, nrm, rgh; public float r, g, b, rough, spec, cutoff; public int lightmap; public bool unlit; }
    [System.Serializable] class XScene
    {
        public List<XPart> parts = new List<XPart>();
        public List<string> lightmaps = new List<string>(), lightmapDirs = new List<string>(), tvmaps = new List<string>(), firemaps = new List<string>();
        public List<string> replaced = new List<string>();
        public string probe;
        public float probeCx, probeCy, probeCz, probeSx, probeSy, probeSz;
        public float frontZ;
        public List<XProp> props = new List<XProp>();
    }

    static void Export()
    {
        var dir = BuildScene.ExportDir;
        BuildScene.RecreateDir(dir);
        var lodge = JsonUtility.FromJson<JLodge>(File.ReadAllText(Path.Combine(ImportDir, "lodge.json")));
        var xs = new XScene { frontZ = lodge.frontZ, replaced = Replace.Keys.Concat(lodge.chunks.Select(c => c.tag).Where(t => !string.IsNullOrEmpty(t) && Removed(t))).Distinct().ToList() };

        int nMaps = LightmapSettings.lightmaps.Length;
        for (int i = 0; i < nMaps; i++)
        {
            xs.lightmaps.Add(CopyTex(Staged($"main_lm{i}"), $"lodge_lm{i}", TextureImporterShape.Texture2D, true));
            var dirMap = Staged($"main_dir{i}");
            xs.lightmapDirs.Add(dirMap != null ? CopyTex(dirMap, $"lodge_lmdir{i}", TextureImporterShape.Texture2D, false) : "");
            xs.tvmaps.Add(CopyTex(Staged($"tv_lm{i}"), $"lodge_tv{i}", TextureImporterShape.Texture2D, true));
            xs.firemaps.Add(CopyTex(Staged($"fire_lm{i}"), $"lodge_fire{i}", TextureImporterShape.Texture2D, true));
        }
        var probe = Object.FindObjectOfType<ReflectionProbe>();
        var probeTex = Staged("main_probe");
        if (probe != null && probeTex != null)
        {
            xs.probe = CopyTex(probeTex, "lodge_probe", TextureImporterShape.TextureCube, true);
            var c = probe.transform.position + probe.center;
            xs.probeCx = c.x; xs.probeCy = c.y; xs.probeCz = c.z;
            xs.probeSx = probe.size.x; xs.probeSy = probe.size.y; xs.probeSz = probe.size.z;
        }

        var texNames = new Dictionary<string, string>();
        string Tex(string path, bool normal, bool linear)
        {
            if (string.IsNullOrEmpty(path)) return "";
            if (texNames.TryGetValue(path, out var n)) return n;
            n = $"lodge_t{texNames.Count}";
            var dst = $"{dir}/{n}{Path.GetExtension(path)}";
            AssetDatabase.CopyAsset(path, dst);
            var ti = (TextureImporter)AssetImporter.GetAtPath(dst);
            ti.textureType = normal ? TextureImporterType.NormalMap : TextureImporterType.Default;
            ti.sRGBTexture = !normal && !linear;
            ti.mipmapEnabled = true; ti.wrapMode = TextureWrapMode.Repeat; ti.anisoLevel = 8;
            ti.maxTextureSize = 1024;
            ti.SaveAndReimport();
            texNames[path] = n;
            return n;
        }

        int k = 0;
        foreach (var p in parts)
        {
            Mesh m;
            int lmIndex = -1;
            if (p.Unlit != null) m = Object.Instantiate(p.Unlit);
            else
            {
                var src = p.R.GetComponent<MeshFilter>().sharedMesh;
                var l2w = p.R.transform.localToWorldMatrix;
                var nrmM = l2w.inverse.transpose;
                var so = p.R.lightmapScaleOffset;
                var uv2 = src.uv2 != null && src.uv2.Length == src.vertexCount ? src.uv2 : src.uv;
                var cols = src.colors != null && src.colors.Length == src.vertexCount ? src.colors : Enumerable.Repeat(Color.white, src.vertexCount).ToArray();
                m = new Mesh { indexFormat = src.vertexCount > 65000 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
                m.vertices = src.vertices.Select(v => l2w.MultiplyPoint3x4(v)).ToArray();
                m.normals = src.normals.Select(v => nrmM.MultiplyVector(v).normalized).ToArray();
                m.uv = src.uv;
                m.uv2 = uv2.Select(u => new Vector2(u.x * so.x + so.z, u.y * so.y + so.w)).ToArray();
                m.colors = cols;
                m.triangles = src.GetTriangles(p.Sub);
                lmIndex = p.R.lightmapIndex;
            }
            m.name = $"lodge_part{k}";
            m.RecalculateBounds();
            AssetDatabase.CreateAsset(m, $"{dir}/{m.name}.asset");
            xs.parts.Add(new XPart
            {
                mesh = m.name, tex = Tex(p.Tex, false, false), nrm = Tex(p.Nrm, true, true), rgh = Tex(p.Rgh, false, true),
                r = p.Col.r, g = p.Col.g, b = p.Col.b, rough = p.Rough, spec = p.Spec, cutoff = p.Cutoff, lightmap = lmIndex, unlit = p.Unlit != null,
            });
            k++;
        }
        xs.props = ExportProps();
        File.WriteAllText($"{dir}/room_scene.json", JsonUtility.ToJson(xs, true));
        AssetDatabase.Refresh();
        Debug.Log($"OlliVR: lodge exported: {k} parts, {xs.lightmaps.Count} lightmap(s), {texNames.Count} textures");
    }

    static string CopyTex(string src, string name, TextureImporterShape shape, bool hdr)
    {
        var dst = $"{BuildScene.ExportDir}/{name}{Path.GetExtension(src)}";
        AssetDatabase.CopyAsset(src, dst);
        if (hdr) BuildScene.Reimport(dst, shape);
        else
        {
            var ti = (TextureImporter)AssetImporter.GetAtPath(dst);
            ti.textureType = TextureImporterType.Default; ti.sRGBTexture = false; ti.mipmapEnabled = true;
            ti.wrapMode = TextureWrapMode.Clamp;
            var ps = ti.GetPlatformTextureSettings("Standalone");
            ps.overridden = true; ps.format = TextureImporterFormat.RGBA32;
            ti.SetPlatformTextureSettings(ps);
            ti.SaveAndReimport();
        }
        return name;
    }
}
