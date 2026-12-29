using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Packs the room built in Blender (blender/bake.py writes blender/out) into its own bundle, shaders/ollivr_toon:
/// the meshes, the light masks, room.json, ctl.json and the ToonRoom shader. Unity must be the game's exact version (2020.3.22f1):
/// the game rejects bundles from other versions.
///   Unity.exe -quit -projectPath unity -executeMethod BuildToon.Build
/// </summary>
public static class BuildToon
{
    const string Dir = "Assets/Generated/Toon", BundleName = "ollivr_toon", BuildDir = "Build/Toon";
    const string ShaderPath = "Assets/Shaders/ToonRoom.shader";

    [MenuItem("OlliVR/Build Toon Room")]
    public static void Build()
    {
        if (!BuildInternal()) EditorApplication.Exit(1);
    }

    static bool BuildInternal()
    {
        var src = Path.GetFullPath(Path.Combine("..", "blender", "out"));
        if (!File.Exists(Path.Combine(src, "room.json"))) { Debug.LogError("OlliVR: run blender/bake.py first: no " + src + "/room.json"); return false; }
        AssetDatabase.DeleteAsset(Dir);
        Directory.CreateDirectory(Dir);
        foreach (var f in Directory.GetFiles(src, "*.bytes")) Import(f);
        File.Copy(Path.Combine(src, "masks.png"), Dir + "/toon_masks.png", true);
        File.Copy(Path.Combine(src, "room.json"), Dir + "/toon_room.json", true);
        File.Copy(Path.Combine(src, "ctl.json"), Dir + "/toon_ctl.json", true);
        AssetDatabase.Refresh();

        var ti = (TextureImporter)AssetImporter.GetAtPath(Dir + "/toon_masks.png");
        ti.textureType = TextureImporterType.Default;
        ti.sRGBTexture = false;
        ti.alphaSource = TextureImporterAlphaSource.FromInput;
        ti.alphaIsTransparency = false;
        ti.mipmapEnabled = true;
        ti.wrapMode = TextureWrapMode.Clamp;
        ti.filterMode = FilterMode.Trilinear;
        ti.anisoLevel = 8;
        ti.maxTextureSize = 4096;
        var ps = ti.GetPlatformTextureSettings("Standalone");
        ps.overridden = true; ps.maxTextureSize = 4096; ps.format = TextureImporterFormat.BC7;
        ti.SetPlatformTextureSettings(ps);
        ti.SaveAndReimport();

        var assets = AssetDatabase.FindAssets("", new[] { Dir }).Select(AssetDatabase.GUIDToAssetPath).Distinct()
            .Where(p => !AssetDatabase.IsValidFolder(p)).Concat(new[] { ShaderPath }).ToArray();
        Directory.CreateDirectory(BuildDir);
        var manifest = BuildPipeline.BuildAssetBundles(BuildDir, new[] { new AssetBundleBuild { assetBundleName = BundleName, assetNames = assets } },
            BuildAssetBundleOptions.ChunkBasedCompression | BuildAssetBundleOptions.StrictMode | BuildAssetBundleOptions.ForceRebuildAssetBundle,
            BuildTarget.StandaloneWindows64);
        if (manifest == null) { Debug.LogError("OlliVR: toon bundle build failed"); return false; }
        var dst = Path.GetFullPath(Path.Combine("..", "shaders", BundleName));
        File.Copy(Path.Combine(BuildDir, BundleName), dst, true);
        Debug.Log($"OlliVR: built {dst} ({assets.Length} assets, {new FileInfo(dst).Length / 1024} KB)");
        return true;
    }

    /// <summary>int nv; per vertex pos3 nrm3 uv2 col3 floats; int ni; indices.</summary>
    static void Import(string file)
    {
        using (var r = new BinaryReader(File.OpenRead(file)))
        {
            int nv = r.ReadInt32();
            var p = new Vector3[nv]; var n = new Vector3[nv]; var uv = new Vector2[nv]; var c = new Color[nv];
            for (int i = 0; i < nv; i++)
            {
                p[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                n[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                uv[i] = new Vector2(r.ReadSingle(), r.ReadSingle());
                c[i] = new Color(r.ReadSingle(), r.ReadSingle(), r.ReadSingle(), 1f);
            }
            var tri = new int[r.ReadInt32()];
            for (int i = 0; i < tri.Length; i++) tri[i] = r.ReadInt32();
            var name = "toon_" + Path.GetFileNameWithoutExtension(file);
            var m = new Mesh { name = name, indexFormat = nv > 65000 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            m.vertices = p; m.normals = n; m.uv = uv; m.colors = c; m.triangles = tri;
            m.RecalculateBounds();
            MeshUtility.Optimize(m);
            AssetDatabase.CreateAsset(m, $"{Dir}/{name}.asset");
        }
    }
}
