using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;

namespace OlliVR
{
    /// <summary>
    /// Exports the procedural lodge for the Unity editor (unity/Assets/Editor/BuildLodge.cs), which rebuilds it
    /// with real materials and models and bakes its lighting. Triggered by BepInEx\OlliVR_export.trigger being
    /// present when the room's lighting finishes baking; writes BepInEx\OlliVR_export\.
    /// Coordinates: room frame with the floor moved to y = 0 (x, z unchanged; the TV wall is at z = frontZ).
    /// </summary>
    internal partial class CozyRoom
    {
        static readonly string[] BuilderNames =
            { "floor", "boards", "wood", "logs", "plain", "rug", "stone", "plaid", "deck", "leather", "sheep", "painting",
              "wool", "cowhide", "map", "wicker", "clock", "sky" };

        void ExportIfRequested(MeshBuilder[] builders)
        {
            var root = BepInEx.Paths.BepInExRootPath;
            var trigger = Path.Combine(root, "OlliVR_export.trigger");
            if (!File.Exists(trigger)) return;
            try { File.Delete(trigger); } catch { }
            var dir = Path.Combine(root, "OlliVR_export");
            try
            {
                if (Directory.Exists(dir)) Directory.Delete(dir, true);
                Directory.CreateDirectory(dir);
                var json = new StringBuilder();
                json.Append("{\n  \"frontZ\": ").Append(F(ZFront)).Append(", \"halfW\": ").Append(F(RoomHalfW))
                    .Append(", \"backZ\": ").Append(F(ZBack))
                    // The TV screen (faces -z), for the TV-only light bake.
                    .Append(", \"tvX\": ").Append(F(TvNowCentre.x)).Append(", \"tvY\": ").Append(F(TvNowCentre.y - Floor)).Append(", \"tvZ\": ").Append(F(TvNowCentre.z))
                    .Append(", \"tvHw\": ").Append(F(TvNowHalf.x)).Append(", \"tvHh\": ").Append(F(TvNowHalf.y))
                    .Append(",\n  \"chunks\": [\n");
                int n = 0;
                for (int b = 0; b < builders.Length && b < BuilderNames.Length; b++)
                    foreach (var (tag, em, file) in builders[b].ExportChunks(dir, BuilderNames[b], Floor))
                    {
                        if (n++ > 0) json.Append(",\n");
                        json.Append($"    {{ \"file\": \"{file}\", \"builder\": \"{BuilderNames[b]}\", \"tag\": \"{tag ?? ""}\", \"emissive\": {(em ? "true" : "false")} }}");
                    }
                json.Append("\n  ],\n  \"lights\": [\n");
                for (int i = 0; i < lights.Count; i++)
                {
                    var l = lights[i];
                    string kind = l.Kind ?? (l.Window ? "window" : l.Fire ? "fire" : l.Lamp ? "lamp" : l.Samples != null ? "chandelier" : "point");
                    var p = l.Window ? WindowCenter : l.Pos;
                    json.Append($"    {{ \"kind\": \"{kind}\", \"x\": {F(p.x)}, \"y\": {F(p.y - Floor)}, \"z\": {F(p.z)}, " +
                                $"\"r\": {F(l.Col.r)}, \"g\": {F(l.Col.g)}, \"b\": {F(l.Col.b)}, \"radius\": {F(l.Radius)}, " +
                                $"\"w\": {F(l.Window ? WindowW : 0f)}, \"h\": {F(l.Window ? WindowH : 0f)} }}");
                    json.Append(i < lights.Count - 1 ? ",\n" : "\n");
                }
                json.Append("  ]\n}\n");
                File.WriteAllText(Path.Combine(dir, "lodge.json"), json.ToString());
                // The procedural textures (Unity has none of them): one PNG per builder, named after the builder.
                for (int b = 0; b < builders.Length && b < BuilderNames.Length; b++)
                {
                    var t = builders[b].Tex?.TryCast<Texture2D>();
                    if (t == null) continue;
                    try { File.WriteAllBytes(Path.Combine(dir, BuilderNames[b] + ".png"), ImageConversion.EncodeToPNG(t)); }
                    catch (System.Exception e) { Plugin.L.LogWarning($"Texture export for {BuilderNames[b]} failed: {e.Message}"); }
                }
                Plugin.L.LogInfo($"Lodge exported for the Unity editor: {n} chunks, {lights.Count} lights -> {dir}");
            }
            catch (System.Exception e) { Plugin.L.LogError("Lodge export failed: " + e); }
        }

        static string F(float v) => v.ToString("0.#####", System.Globalization.CultureInfo.InvariantCulture);

        partial class MeshBuilder
        {
            /// <summary>
            /// Writes one binary chunk per (tag, emissive) group: int vertexCount, then per vertex position (3),
            /// normal (3), uv (2), colour (4) as floats; int indexCount, then the indices.
            /// </summary>
            public IEnumerable<(string tag, bool emissive, string file)> ExportChunks(string dir, string name, float floorY)
            {
                var groups = new Dictionary<(string, bool), (List<int> idx, Dictionary<int, int> map)>();
                for (int t = 0; t + 2 < tris.Count; t += 3)
                {
                    int a = tris[t];
                    var key = (tag[a], emissive[a]);
                    if (!groups.TryGetValue(key, out var g)) groups[key] = g = (new List<int>(), new Dictionary<int, int>());
                    for (int k = 0; k < 3; k++)
                    {
                        int v = tris[t + k];
                        if (!g.map.TryGetValue(v, out int nv)) { nv = g.map.Count; g.map[v] = nv; }
                        g.idx.Add(nv);
                    }
                }
                int c = 0;
                foreach (var kv in groups)
                {
                    var (tagName, em) = kv.Key;
                    var (idx, map) = kv.Value;
                    var verts = new int[map.Count];
                    foreach (var m in map) verts[m.Value] = m.Key;
                    string file = $"{name}_{c++}.bytes";
                    using (var w = new BinaryWriter(File.Create(Path.Combine(dir, file))))
                    {
                        w.Write(verts.Length);
                        foreach (int v in verts)
                        {
                            var p = pos[v]; var n = nrm[v]; var t = uv[v]; var col = tint[v];
                            w.Write(p.x); w.Write(p.y - floorY); w.Write(p.z);
                            w.Write(n.x); w.Write(n.y); w.Write(n.z);
                            w.Write(t.x); w.Write(t.y);
                            w.Write(col.r); w.Write(col.g); w.Write(col.b); w.Write(Alpha);
                        }
                        w.Write(idx.Count);
                        foreach (int i in idx) w.Write(i);
                    }
                    yield return (tagName, em, file);
                }
            }
        }
    }
}
