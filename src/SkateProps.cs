using System.Collections.Generic;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.ResourceLocations;

namespace OlliVR
{
    /// <summary>
    /// The skater's touches in the room: the game's own decks, boards, wheels, helmet, knee pads, shoes, level art and
    /// crew logos, loaded at runtime through the game's Addressables (nothing of the game ships with the mod) and put
    /// in the slots of the room's design (blender/room.py).
    /// </summary>
    internal sealed class SkateProps
    {
        /// <summary>A place for a piece of gear. The frame of each kind is in Make.</summary>
        public struct Slot
        {
            public string Name, Kind; public string[] Keys;
            public Vector3 Pos; public Quaternion Rot; public float Size, W, H;
            public float Tone;   // 1 = in the light, 0 = in shadow
        }

        struct Piece { public Mesh Mesh; public Texture Tex; public float Cutoff; }
        sealed class Placed { public Slot Prop; public readonly List<Piece> Pieces = new(); }

        readonly List<Placed> placed = new();
        Dictionary<string, List<IResourceLocation>> locs;
        readonly Dictionary<string, GameObject> prefabs = new();
        readonly Dictionary<string, Texture2D> images = new();
        bool done;

        public bool Done => done;

        /// <summary>Loads and places everything once (blocking, a fraction of a second), after the room is up.</summary>
        public void Build(ToonRoom room)
        {
            if (done || room == null || !room.Ready) return;
            done = true;
            var sw = System.Diagnostics.Stopwatch.StartNew();
            try { FindLocations(); }
            catch (System.Exception e) { Plugin.L.LogWarning("Skate props: the game's asset catalogue is not readable: " + e.Message); return; }
            int n = 0;
            foreach (var p in room.PropSlots)
            {
                try
                {
                    var pl = new Placed { Prop = p };
                    Make(pl);
                    if (pl.Pieces.Count > 0) { placed.Add(pl); n++; }
                    else Plugin.L.LogWarning($"Skate props: nothing for '{p.Name}' ({p.Kind} {string.Join(", ", p.Keys)})");
                }
                catch (System.Exception e) { Plugin.L.LogWarning($"Skate props: '{p.Name}' failed: {e.Message}"); }
            }
            Plugin.L.LogInfo($"Skate props: {n} of {room.PropSlots.Count} placed in {sw.ElapsedMilliseconds} ms.");
        }

        public void Draw(ToonRoom room, Matrix4x4 model)
        {
            foreach (var pl in placed)
                foreach (var pc in pl.Pieces)
                    room.DrawProp(pc.Mesh, pc.Tex, model, pl.Prop.Tone, pc.Cutoff);
        }

        // ---- the game's assets ---------------------------------------------------------------------------

        /// <summary>Every addressable location by its internal id (the asset path in the game's project).</summary>
        void FindLocations()
        {
            if (locs != null) return;
            locs = new Dictionary<string, List<IResourceLocation>>();
            var en = Addressables.ResourceLocators.GetEnumerator().Cast<Il2CppSystem.Collections.IEnumerator>();
            while (en.MoveNext())
            {
                var map = en.Current.TryCast<UnityEngine.AddressableAssets.ResourceLocators.ResourceLocationMap>();
                if (map == null) continue;
                foreach (var kv in map.Locations)
                {
                    var list = kv.Value.Cast<Il2CppSystem.Collections.Generic.ICollection<IResourceLocation>>();
                    var arr = new Il2CppReferenceArray<IResourceLocation>(list.Count);
                    list.CopyTo(arr, 0);
                    foreach (var l in arr)
                    {
                        var id = l.InternalId;
                        if (string.IsNullOrEmpty(id) || !id.StartsWith("Assets/")) continue;
                        if (!locs.TryGetValue(id, out var ls)) locs[id] = ls = new List<IResourceLocation>();
                        if (!ls.Contains(l)) ls.Add(l);
                    }
                }
            }
        }

        IResourceLocation Location(string key, string type)
        {
            if (!locs.TryGetValue(key, out var ls) || ls.Count == 0) return null;
            foreach (var l in ls) if (l.ResourceType != null && l.ResourceType.Name == type) return l;
            return ls[0];
        }

        GameObject Prefab(string key)
        {
            if (prefabs.TryGetValue(key, out var go)) return go;
            var loc = Location(key, "GameObject");
            go = loc != null ? Addressables.LoadAssetAsync<GameObject>(loc).WaitForCompletion() : null;   // never released: kept for the session
            prefabs[key] = go;
            if (go == null) Plugin.L.LogWarning($"Skate props: no prefab '{key}'");
            return go;
        }

        Texture2D Image(string key)
        {
            if (images.TryGetValue(key, out var t)) return t;
            var loc = Location(key, "Texture2D");
            t = loc != null ? Addressables.LoadAssetAsync<Texture2D>(loc).WaitForCompletion() : null;
            images[key] = t;
            if (t == null) Plugin.L.LogWarning($"Skate props: no image '{key}'");
            return t;
        }

        /// <summary>The prefab's meshes: mesh, texture and its matrix relative to the prefab root.</summary>
        static List<(Mesh mesh, Texture tex, Matrix4x4 m)> Meshes(GameObject go)
        {
            var l = new List<(Mesh, Texture, Matrix4x4)>();
            if (go == null) return l;
            var rootInv = go.transform.worldToLocalMatrix;
            foreach (var r in go.GetComponentsInChildren<Renderer>(true))
            {
                Mesh mesh = null;
                var smr = r.TryCast<SkinnedMeshRenderer>();
                if (smr != null) mesh = smr.sharedMesh;
                else { var mf = r.GetComponent<MeshFilter>(); if (mf != null) mesh = mf.sharedMesh; }
                if (mesh == null || !mesh.isReadable) continue;
                l.Add((mesh, r.sharedMaterial != null ? r.sharedMaterial.mainTexture : null, rootInv * r.transform.localToWorldMatrix));
            }
            return l;
        }

        // Game boards and wheels lie with their length along z, width along y and the graphic (underside) towards
        // +x; the slot frame has the length along +y and the graphic towards +z.
        static readonly Matrix4x4 BoardAxes = new(new Vector4(0, 0, 1, 0), new Vector4(1, 0, 0, 0), new Vector4(0, 1, 0, 0), new Vector4(0, 0, 0, 1));

        void Make(Placed pl)
        {
            var p = pl.Prop;
            var slot = Matrix4x4.TRS(p.Pos, p.Rot, Vector3.one);
            switch (p.Kind)
            {
                case "deck":
                case "board":
                {
                    // Only the deck itself from the deck item (some come with their own trucks and wheels).
                    var all = Meshes(Prefab(p.Keys[0]));
                    if (all.Count == 0) return;
                    var deck = all[0];
                    foreach (var x in all) if (x.mesh.bounds.size.sqrMagnitude > deck.mesh.bounds.size.sqrMagnitude) deck = x;
                    // Some decks are one mesh with their trucks and wheels (thicker than a deck's ~0.2 with its kicks):
                    // keep the deck's depth from the grip side (game -x) down.
                    var full = Bounds(deck.mesh, deck.m, null);
                    float cutX = full.min.x + 0.21f;
                    System.Func<Vector3, bool> deckOnly = full.size.x > 0.3f ? v => v.x < cutX : null;
                    var db = deckOnly != null ? Bounds(deck.mesh, deck.m, deckOnly) : full;
                    // Origin on the graphic at mid-length; scaled to the slot's length.
                    var c = slot * Matrix4x4.Scale(Vector3.one * (p.Size / Mathf.Max(1e-3f, db.size.z))) * BoardAxes *
                            Matrix4x4.Translate(-new Vector3(db.max.x, db.center.y, db.center.z));
                    var dm = deck.m;
                    pl.Pieces.Add(new Piece { Mesh = Bake(deck.mesh, c * dm, deckOnly == null ? null : v => deckOnly(dm.MultiplyPoint3x4(v))), Tex = deck.tex });
                    if (p.Kind == "board")
                        for (int k = 1; k < p.Keys.Length; k++)
                            foreach (var (mesh, tex, m) in Meshes(Prefab(p.Keys[k])))
                                pl.Pieces.Add(new Piece { Mesh = Bake(mesh, c * m, null), Tex = tex });
                    break;
                }
                case "wheel":
                {
                    var ws = Meshes(Prefab(p.Keys[0]));
                    if (ws.Count == 0) return;
                    var (mesh, tex, _) = ws[0];   // one wheel of the set, at its own origin
                    var b = mesh.bounds;
                    var c = slot * Matrix4x4.Scale(Vector3.one * (p.Size / Mathf.Max(1e-3f, Mathf.Max(b.size.x, b.size.z)))) * BoardAxes * Matrix4x4.Translate(-b.center);
                    pl.Pieces.Add(new Piece { Mesh = Bake(mesh, c, null), Tex = tex });
                    break;
                }
                case "helmet":
                case "padL": case "padR":
                case "shoeL": case "shoeR":
                {
                    // Character gear, as modelled on the character (y up). Pairs are split at x = 0.
                    System.Func<Vector3, bool> keep = p.Kind.EndsWith("L") ? v => v.x < 0 : p.Kind.EndsWith("R") ? v => v.x > 0 : null;
                    foreach (var (mesh, tex, m) in Meshes(Prefab(p.Keys[0])))
                    {
                        var b = Bounds(mesh, m, keep);
                        if (b.size == Vector3.zero) continue;
                        bool shoe = p.Kind.StartsWith("shoe");
                        float dim = shoe ? Mathf.Max(b.size.x, b.size.z) : Mathf.Max(b.size.x, Mathf.Max(b.size.y, b.size.z));
                        var origin = shoe ? new Vector3(b.center.x, b.min.y, b.center.z) : b.center;
                        var c = slot * Matrix4x4.Scale(Vector3.one * (p.Size / Mathf.Max(1e-3f, dim))) * Matrix4x4.Translate(-origin) * m;
                        pl.Pieces.Add(new Piece { Mesh = Bake(mesh, c, keep == null ? null : v => keep(m.MultiplyPoint3x4(v))), Tex = tex });
                    }
                    break;
                }
                case "poster":
                case "sticker":
                {
                    var img = Image(p.Keys[0]);
                    if (img == null) return;
                    float w = p.W, h = p.H;
                    var uv0 = Vector2.zero; var uv1 = Vector2.one;
                    float aspect = img.width / (float)Mathf.Max(1, img.height);
                    if (p.Kind == "sticker") h = w / aspect;
                    else if (aspect > w / h) { float span = (w / h) / aspect; uv0.x = 0.5f - span / 2; uv1.x = 0.5f + span / 2; }   // cover: crop the sides
                    else { float span = aspect / (w / h); uv0.y = 0.5f - span / 2; uv1.y = 0.5f + span / 2; }
                    pl.Pieces.Add(new Piece { Mesh = Quad(slot, w, h, uv0, uv1), Tex = img, Cutoff = p.Kind == "sticker" ? 0.5f : 0f });
                    break;
                }
                default:
                    Plugin.L.LogWarning($"Skate props: unknown kind '{p.Kind}'");
                    break;
            }
        }

        static Bounds Bounds(Mesh mesh, Matrix4x4 m, System.Func<Vector3, bool> keep)
        {
            var v = mesh.vertices;
            bool any = false; var b = new Bounds();
            foreach (var x in v)
            {
                var w = m.MultiplyPoint3x4(x);
                if (keep != null && !keep(w)) continue;
                if (!any) { b = new Bounds(w, Vector3.zero); any = true; } else b.Encapsulate(w);
            }
            return b;
        }

        /// <summary>A copy of the mesh with its vertices moved by m (into room space), optionally only the triangles kept.</summary>
        static Mesh Bake(Mesh src, Matrix4x4 m, System.Func<Vector3, bool> keepLocal)
        {
            var v = src.vertices; var n = src.normals; var uv = src.uv; var tris = src.triangles;
            if (keepLocal != null)
            {
                var kept = new List<int>(tris.Length);
                for (int t = 0; t + 2 < tris.Length; t += 3)
                {
                    var cen = (v[tris[t]] + v[tris[t + 1]] + v[tris[t + 2]]) / 3f;
                    if (keepLocal(cen)) { kept.Add(tris[t]); kept.Add(tris[t + 1]); kept.Add(tris[t + 2]); }
                }
                tris = kept.ToArray();
            }
            var outV = new Vector3[v.Length];
            for (int i = 0; i < v.Length; i++) outV[i] = m.MultiplyPoint3x4(v[i]);
            var mesh = new Mesh { hideFlags = HideFlags.HideAndDontSave, indexFormat = v.Length > 65000 ? UnityEngine.Rendering.IndexFormat.UInt32 : UnityEngine.Rendering.IndexFormat.UInt16 };
            mesh.vertices = outV;
            if (n != null && n.Length == v.Length)
            {
                var outN = new Vector3[n.Length];
                for (int i = 0; i < n.Length; i++) outN[i] = m.MultiplyVector(n[i]).normalized;
                mesh.normals = outN;
            }
            if (uv != null && uv.Length == v.Length) mesh.uv = uv;
            var white = new Color[v.Length];
            for (int i = 0; i < white.Length; i++) white[i] = Color.white;
            mesh.colors = white;   // the game's vertex colours mean something else to its own shader
            mesh.triangles = tris;
            if (n == null || n.Length != v.Length) mesh.RecalculateNormals();
            mesh.RecalculateBounds();
            Object.DontDestroyOnLoad(mesh);
            return mesh;
        }

        static Mesh Quad(Matrix4x4 slot, float w, float h, Vector2 uv0, Vector2 uv1)
        {
            var mesh = new Mesh { hideFlags = HideFlags.HideAndDontSave };
            mesh.vertices = new[]
            {
                slot.MultiplyPoint3x4(new Vector3(-w / 2, -h / 2, 0)), slot.MultiplyPoint3x4(new Vector3(w / 2, -h / 2, 0)),
                slot.MultiplyPoint3x4(new Vector3(-w / 2, h / 2, 0)), slot.MultiplyPoint3x4(new Vector3(w / 2, h / 2, 0)),
            };
            var nz = slot.MultiplyVector(Vector3.forward).normalized;
            mesh.normals = new[] { nz, nz, nz, nz };
            mesh.uv = new[] { new Vector2(uv0.x, uv0.y), new Vector2(uv1.x, uv0.y), new Vector2(uv0.x, uv1.y), new Vector2(uv1.x, uv1.y) };
            mesh.colors = new[] { Color.white, Color.white, Color.white, Color.white };
            mesh.triangles = new[] { 0, 2, 1, 1, 2, 3 };
            mesh.RecalculateBounds();
            Object.DontDestroyOnLoad(mesh);
            return mesh;
        }
    }
}
