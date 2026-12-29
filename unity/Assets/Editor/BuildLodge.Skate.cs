using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// The skater's touches. The game's own gear (decks, boards, wheels, helmet, knee pads, shoes, level art and crew
/// logos) is loaded by the mod at runtime from the game (src/SkateProps.cs): the bake only knows where each piece
/// goes (a "slot"), stands in a plain proxy for its shadows, and bakes a light probe there to light it. Pieces that
/// are not the game's (peg rail, shelf brackets, door mat, skate tool, tin, sticker crate, snowboard) are baked
/// like the rest of the room.
///
/// Slot frames (what the mod maps the game's meshes to; room space, metres):
///  deck, board: length along +y, graphic (underside) towards +z, origin on the graphic at mid-length; Size = length
///  wheel:       axle along +x, origin at the centre; Size = diameter
///  helmet, padL/padR: character space (y up, front +z), origin at the centre; Size = largest dimension
///  shoeL/shoeR: character space, origin at the middle of the sole; Size = length
///  poster, sticker: a quad in xy facing +z, centred; W x H (a sticker's H follows the image's aspect)
/// </summary>
public static partial class BuildLodge
{
    const string Items = "Assets/Art/Player/Customisation Item Prefabs/";
    static string Deck(string name) => Items + "New Customisation Items/Skateboard_Board - " + name + ".prefab";
    static string NpcDeck(string name) => Items + "NPC/Skateboard_Board - " + name + ".prefab";
    static string Trucks(string name) => Items + "New Customisation Items/Skateboard_Trucks - " + name + ".prefab";
    static string Wheels(string name) => Items + "New Customisation Items/Skateboard_Wheels - " + name + ".prefab";
    const string PosterArt = "Assets/Design/Levels/Sunshine Valley/005_Lemonade_Promenade_FINISHED (1).png";   // bright: reads in the dim corner
    const string LogoArt = "Assets/Art/UI/Textures/Logo_Test_Loc/Logo_Lrg_enGB.png";
    static readonly string[] StickerArt =
    {
        "Assets/Design/Levels/Cloverbrook/CrustyGreensCrew_2021_Trans.png",
        "Assets/Design/Levels/Sketchside/SludgeGuy_2021.png",
        "Assets/Design/Levels/Burnt Rock/P6_BoneDawgs_12Oct2020.png",
    };

    class Slot
    {
        public string Name, Kind; public string[] Keys;
        public Vector3 Pos; public Quaternion Rot = Quaternion.identity;
        public float Size, W, H; public Vector3 ProbeAt; public float[] Sh;
    }
    static readonly List<Slot> slots = new List<Slot>();
    static Material proxyMat;

    static Slot AddSlot(string name, string kind, Vector3 pos, Quaternion rot, float size, Vector3 probeAt, params string[] keys)
    {
        var s = new Slot { Name = name, Kind = kind, Keys = keys, Pos = pos, Rot = rot, Size = size, ProbeAt = probeAt };
        slots.Add(s);
        return s;
    }

    /// <summary>A stand-in for a piece the mod draws: casts its shadow in the bake, lit by probes, not exported.</summary>
    static GameObject Proxy(PrimitiveType type, Vector3 pos, Quaternion rot, Vector3 scale)
    {
        var go = GameObject.CreatePrimitive(type);
        go.name = "Proxy_" + type;
        go.transform.SetPositionAndRotation(pos, rot);
        go.transform.localScale = scale;
        if (proxyMat == null)
        {
            proxyMat = new Material(Shader.Find("Standard")) { color = new Color(0.45f, 0.42f, 0.4f), doubleSidedGI = true };
            AssetDatabase.CreateAsset(proxyMat, $"{SrcDir}/mat{matNo++}.mat");
        }
        var r = go.GetComponent<MeshRenderer>();
        r.sharedMaterial = proxyMat;
        r.receiveGI = ReceiveGI.LightProbes;
        GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.ContributeGI);
        return go;
    }

    /// <summary>A baked piece built from a mesh (a primitive or generated), with a texture or a plain colour.</summary>
    static GameObject AddMesh(string name, Mesh src, Vector3 pos, Quaternion rot, Vector3 scale, string tex, string nrm, Color col, float rough, float spec)
    {
        var mesh = Object.Instantiate(src);
        Unwrapping.GenerateSecondaryUVSet(mesh);
        AssetDatabase.CreateAsset(mesh, $"{SrcDir}/skate_{name}_{meshNoSkate++}.asset");
        var go = new GameObject(name);
        go.transform.SetPositionAndRotation(pos, rot);
        go.transform.localScale = scale;
        go.AddComponent<MeshFilter>().sharedMesh = mesh;
        var r = go.AddComponent<MeshRenderer>();
        r.sharedMaterial = BakeMaterial(Shader.Find("Standard"), tex);
        r.sharedMaterial.color = col;
        r.receiveGI = ReceiveGI.Lightmaps;
        GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.ContributeGI | StaticEditorFlags.ReflectionProbeStatic);
        go.AddComponent<MeshCollider>().sharedMesh = mesh;
        parts.Add(new Part { R = r, Tex = tex, Nrm = nrm, Col = col, Rough = rough, Spec = spec });
        return go;
    }
    static int meshNoSkate;

    static Mesh Builtin(string name) => Resources.GetBuiltinResource<Mesh>(name + ".fbx");
    static GameObject Box(string name, Vector3 pos, Quaternion rot, Vector3 size, string tex, string nrm, Color col, float rough = 0.6f, float spec = 0.4f)
        => AddMesh(name, Builtin("Cube"), pos, rot, size, tex, nrm, col, rough, spec);
    /// <summary>A cylinder along its local y; size = (diameter, length, diameter).</summary>
    static GameObject Cyl(string name, Vector3 pos, Quaternion rot, float diameter, float length, string tex, Color col, float rough = 0.4f, float spec = 0.8f)
        => AddMesh(name, Builtin("Cylinder"), pos, rot, new Vector3(diameter, length / 2f, diameter), tex, null, col, rough, spec);

    static Vector3 Ray(Vector3 from, Vector3 dir, Vector3 fallback)
        => Physics.Raycast(from, dir, out var hit, 5f) ? hit.point : fallback;

    static string WoodTex => $"{PH}/Textures/wood_table_worn/wood_table_worn_diff_1k.jpg";
    static string WoodNrm => $"{PH}/Textures/wood_table_worn/wood_table_worn_nor_gl_1k.jpg";

    static readonly Color Iron = new Color(0.07f, 0.07f, 0.075f), Steel = new Color(0.55f, 0.56f, 0.58f);

    static void BuildSkate(JLodge lodge, Dictionary<string, GameObject> placed, List<float> shelfTops)
    {
        slots.Clear();
        float zB = lodge.backZ + 0.112f;          // back wall: the logs' front
        float xR = lodge.halfW - 0.112f;          // right wall
        // Every baked piece gets a collider, so the walls and surfaces can be found with rays.
        foreach (var p in parts) if (p.R != null && p.R.GetComponent<Collider>() == null) p.R.gameObject.AddComponent<MeshCollider>().sharedMesh = p.R.GetComponent<MeshFilter>().sharedMesh;
        foreach (var g in placed.Values) AddColliders(g);

        // ---- 1. deck wall: four decks on the back wall above the rocking chair (where the snowshoes were) ----
        string[] wallDecks = { Deck("HERO_01"), Deck("CRUZ_01"), Deck("SUZE-STEEZE_01"), Deck("GNARLY-MIKE_01") };
        float[] dx = { -1.50f, -1.82f, -2.14f, -2.46f }, dy = { 1.52f, 1.62f, 1.52f, 1.62f };
        for (int i = 0; i < 4; i++)
        {
            var pos = new Vector3(dx[i], dy[i], zB + 0.075f);   // the kicktails touch the logs
            AddSlot("walldeck" + i, "deck", pos, Quaternion.identity, 0.8f, pos + new Vector3(0, 0, 0.3f), wallDecks[i]);
            Proxy(PrimitiveType.Cube, new Vector3(dx[i], dy[i], zB + 0.045f), Quaternion.identity, new Vector3(0.2f, 0.78f, 0.05f));
        }

        // ---- 6. the spare board, leaning in the corner under the deck wall; and the board by the door ----
        LeaningBoard("spareboard", -2.55f, zB, NpcDeck("DUSTY_01"), Trucks("TENZAS_01"), Wheels("JUICE_01"));
        LeaningBoard("doorboard", 0.40f, zB, Deck("CHIFFON_01"), Trucks("SILVAS_01"), Wheels("FRESH_01"));

        // ---- 2. deck shelf on the TV wall, left of the screen and above the plant: spray cans and two wheels ----
        {
            // High enough to clear the plant, near enough to the screen to catch its glow.
            var hit = Ray(new Vector3(-1.72f, 1.8f, 1.4f), Vector3.forward, new Vector3(-1.72f, 1.8f, lodge.frontZ));
            float zF = hit.z, y = 1.8f, x = -1.72f, zc = zF - 0.11f;
            // Graphic down (you see it from the sofa), length along the wall.
            AddSlot("shelfdeck", "deck", new Vector3(x, y, zc), Quaternion.LookRotation(Vector3.down, Vector3.right), 0.8f,
                    new Vector3(x, y + 0.25f, zF - 0.35f), NpcDeck("TREJO_01"));
            var top = Proxy(PrimitiveType.Cube, new Vector3(x, y + 0.007f, zc), Quaternion.identity, new Vector3(0.62f, 0.014f, 0.2f));
            foreach (float bx in new[] { x - 0.25f, x + 0.25f })
            {
                Box("bracket_wall", new Vector3(bx, y - 0.065f, zF - 0.003f), Quaternion.identity, new Vector3(0.024f, 0.13f, 0.005f), null, null, Iron, 0.5f, 0.5f);
                Box("bracket_arm", new Vector3(bx, y - 0.004f, zF - 0.095f), Quaternion.identity, new Vector3(0.024f, 0.006f, 0.19f), null, null, Iron, 0.5f, 0.5f);
            }
            Physics.SyncTransforms();
            DropOn("spray_paint_bottles_02", new Vector3(x - 0.2f, y + 0.4f, zc), 0.2f, 160f);
            for (int i = 0; i < 2; i++)
            {
                var wp = new Vector3(x + 0.12f + i * 0.045f, y + 0.014f + 0.027f, zc + (i == 0 ? 0.01f : -0.015f));
                AddSlot("shelfwheel" + i, "wheel", wp, Quaternion.Euler(0, i * 15f, 0), 0.054f, new Vector3(x, y + 0.25f, zF - 0.35f), Wheels("FRESH_01"));
            }
            Object.DestroyImmediate(top.GetComponent<Collider>());
        }

        // ---- 4. by the door: a peg rail with the helmet and knee pads ----
        {
            float rx = 2.4f, ry = 1.62f;
            Box("pegrail", new Vector3(rx, ry, zB + 0.0125f), Quaternion.identity, new Vector3(0.5f, 0.08f, 0.025f), WoodTex, WoodNrm, new Color(0.62f, 0.45f, 0.3f), 0.6f, 0.3f);
            var pegDir = new Vector3(0, Mathf.Sin(15f * Mathf.Deg2Rad), Mathf.Cos(15f * Mathf.Deg2Rad));
            foreach (float px in new[] { rx - 0.16f, rx, rx + 0.16f })
                Cyl("peg", new Vector3(px, ry - 0.01f, zB + 0.025f) + pegDir * 0.035f, Quaternion.FromToRotation(Vector3.up, pegDir), 0.022f, 0.07f,
                    WoodTex, new Color(0.55f, 0.4f, 0.27f), 0.6f, 0.3f);
            var probe = new Vector3(rx, 1.45f, zB + 0.45f);
            var hp = new Vector3(rx - 0.16f, 1.47f, zB + 0.13f);
            AddSlot("helmet", "helmet", hp, Quaternion.Euler(12f, 25f, 0), 0.27f, probe, Items + "New Customisation Items/Hat - NOTEC-HELMET_01.prefab");
            Proxy(PrimitiveType.Sphere, hp, Quaternion.identity, Vector3.one * 0.24f);
            string pads = Items + "NPC/KneePads - JACKAL-KNEEPADS_01.prefab";
            AddSlot("padL", "padL", new Vector3(rx + 0.13f, 1.47f, zB + 0.07f), Quaternion.Euler(0, 0, 8f), 0.2f, probe, pads);
            AddSlot("padR", "padR", new Vector3(rx + 0.2f, 1.44f, zB + 0.08f), Quaternion.Euler(0, 0, -6f), 0.2f, probe, pads);
            Proxy(PrimitiveType.Cube, new Vector3(rx + 0.165f, 1.455f, zB + 0.07f), Quaternion.identity, new Vector3(0.17f, 0.18f, 0.08f));

            // ---- 5. a coir mat in front of the door with the skate shoes on it ----
            string wicker = $"{PH}/Models/wicker_basket_01/textures/wicker_basket_01_diff_1k.jpg";
            var mat = new Vector3(1.45f, 0.006f, zB + 0.26f);   // in front of the door
            Box("doormat", mat, Quaternion.Euler(0, -4f, 0), new Vector3(0.52f, 0.012f, 0.34f), wicker, null, new Color(0.85f, 0.7f, 0.5f), 0.9f, 0.05f);
            string shoes = Items + "NPC/Feet - DUSTY-SHOES_01.prefab";
            var sp = mat + new Vector3(0, 0.25f, 0.35f);
            AddSlot("shoeL", "shoeL", mat + new Vector3(-0.1f, 0.006f, 0.0f), Quaternion.Euler(0, 6f, 0), 0.28f, sp, shoes);
            AddSlot("shoeR", "shoeR", mat + new Vector3(0.09f, 0.006f, 0.02f), Quaternion.Euler(0, -10f, 0), 0.28f, sp, shoes);
            Proxy(PrimitiveType.Cube, mat + new Vector3(0, 0.05f, 0.01f), Quaternion.identity, new Vector3(0.34f, 0.09f, 0.26f));
        }

        // ---- 3. the snowboard leaning in the back-right corner (on the right wall, clear of the poster) ----
        {
            float lean = 12f * Mathf.Deg2Rad;
            var up = new Vector3(Mathf.Sin(lean), Mathf.Cos(lean), 0);
            var toWall = new Vector3(Mathf.Cos(lean), -Mathf.Sin(lean), 0);
            var rot = Quaternion.LookRotation(toWall, up);   // base (-z) towards the room
            var c = new Vector3(xR - 0.2f, 0.75f, zB + 0.19f);
            AddMesh("snowboard_top", SnowboardMesh(true), c, rot, Vector3.one, WoodTex, WoodNrm, new Color(0.75f, 0.55f, 0.38f), 0.5f, 0.4f);
            AddMesh("snowboard_base", SnowboardMesh(false), c, rot, Vector3.one, null, null, new Color(0.09f, 0.36f, 0.34f), 0.3f, 0.9f);   // deep teal base
            var s = AddSlot("snowboardlogo", "sticker", c + rot * new Vector3(0, 0.12f, -0.0075f), rot * Quaternion.Euler(0, 180f, 0) * Quaternion.Euler(0, 0, 90f), 0.44f,
                            c + new Vector3(-0.35f, 0.1f, 0), LogoArt);
            s.W = 0.44f;
        }

        // ---- 7. the coffee table: a skate tool and two wheels beside the gamepad, mug and candle ----
        {
            float TopAt(float x, float z) => Ray(new Vector3(x, 1.2f, z), Vector3.down, new Vector3(x, 0.45f, z)).y;
            float ty = TopAt(0.12f, 1.25f);
            SkateTool(new Vector3(0.12f, ty, 1.25f), Quaternion.Euler(0, 20f, 0));
            var probe = new Vector3(-0.2f, ty + 0.15f, 1.0f);
            float wy = TopAt(-0.38f, 1.25f);
            AddSlot("tablewheel0", "wheel", new Vector3(-0.39f, wy + 0.018f, 1.24f), Quaternion.FromToRotation(Vector3.right, Vector3.up), 0.054f, probe, Wheels("PINK_01"));
            AddSlot("tablewheel1", "wheel", new Vector3(-0.32f, wy + 0.027f, 1.27f), Quaternion.Euler(0, 70f, 0), 0.054f, probe, Wheels("PINK_01"));
        }

        // ---- 8. the bookshelf: a tin of bearings with spare wheels lined up beside it ----
        if (placed.TryGetValue("bookshelf", out var shelf) && shelf != null && shelfTops.Count > 2)
        {
            var sb = WorldBounds(shelf);
            float y = shelfTops[2], z = sb.center.z + 0.02f;
            float x = sb.center.x + sb.size.x * 0.28f;
            Cyl("bearingtin", new Vector3(x, y + 0.04f, z), Quaternion.identity, 0.085f, 0.08f, null, new Color(0.32f, 0.3f, 0.27f), 0.35f, 0.9f);
            var probe = new Vector3(x - 0.05f, y + 0.12f, sb.max.z + 0.12f);
            for (int i = 0; i < 2; i++)
                AddSlot("shelfwheel_b" + i, "wheel", new Vector3(x + 0.085f + i * 0.036f, y + 0.027f, z), Quaternion.identity, 0.054f, probe, Wheels("SLIME_01"));
        }

        // ---- 9. a sticker-covered crate by the TV cabinet ----
        {
            var go = Instantiate("wooden_crate_02");
            if (go != null)
            {
                var b = WorldBounds(go);
                go.transform.localScale *= 0.62f / Mathf.Max(1e-3f, b.size.x);
                b = WorldBounds(go);
                var zF = Ray(new Vector3(1.52f, 0.2f, 1.4f), Vector3.forward, new Vector3(1.52f, 0.2f, lodge.frontZ)).z;
                go.transform.position += new Vector3(1.52f - b.center.x, -b.min.y, zF - 0.03f - b.max.z);
                Register(go, "wooden_crate_02");
                AddColliders(go);
                b = WorldBounds(go);
                Physics.SyncTransforms();
                var probe = new Vector3(b.center.x, 0.45f, b.min.z - 0.3f);
                float[] sx = { -0.17f, 0.0f, 0.16f }, sy = { 0.55f, 0.4f, 0.6f }, roll = { -8f, 4f, 10f }, sw = { 0.15f, 0.11f, 0.13f };
                for (int i = 0; i < 3; i++)
                {
                    var s = AddSlot("sticker" + i, "sticker", new Vector3(b.center.x + sx[i], b.min.y + b.size.y * sy[i], b.min.z - 0.004f),
                                    Quaternion.Euler(0, 180f, roll[i]), sw[i], probe, StickerArt[i]);
                    s.W = sw[i];
                }
            }
        }

        // ---- 10. a skate poster (the game's level art) in the gilt frame on the right wall ----
        if (placed.TryGetValue("painting1", out var frame) && frame != null)
        {
            var canvas = CanvasBounds(frame);
            if (canvas.HasValue)
            {
                var cb = canvas.Value;
                var s = AddSlot("poster", "poster", new Vector3(cb.min.x - 0.004f, cb.center.y, cb.center.z), Quaternion.LookRotation(Vector3.left, Vector3.up), 0f,
                                cb.center + new Vector3(-0.35f, 0, 0), PosterArt);
                s.W = cb.size.z; s.H = cb.size.y;
            }
            else Debug.LogWarning("OlliVR: no canvas found in the painting frame; no poster");
        }

        // Light probes at every slot (a few more around the room keep the tetrahedralisation happy).
        var probes = new GameObject("SkateProbes").AddComponent<LightProbeGroup>();
        probes.probePositions = slots.Select(s => s.ProbeAt)
            .Concat(new[] { new Vector3(-2f, 0.5f, -2f), new Vector3(2f, 0.5f, -2f), new Vector3(-2f, 2.2f, 1.8f), new Vector3(2f, 2.2f, 1.8f), new Vector3(0, 1.2f, 0) })
            .ToArray();
        Debug.Log($"OlliVR: {slots.Count} skate prop slots");
    }

    /// <summary>A full board standing on its tail, leaning back on the back wall, wheels towards the room.</summary>
    static void LeaningBoard(string name, float x, float zB, string deck, string trucks, string wheels)
    {
        var rot = Quaternion.Euler(-15f, 0, 0);
        var pos = new Vector3(x, 0.41f, zB + 0.175f);
        AddSlot(name, "board", pos, rot, 0.8f, pos + new Vector3(0, 0.2f, 0.4f), deck, trucks, wheels);
        Proxy(PrimitiveType.Cube, pos + rot * new Vector3(0, 0, 0.0f), rot, new Vector3(0.21f, 0.8f, 0.1f));
    }

    /// <summary>A T-shaped skate tool lying on a surface: handle, cross bar and three sockets.</summary>
    static void SkateTool(Vector3 at, Quaternion yaw)
    {
        var flat = Quaternion.Euler(0, 0, 90f);   // cylinders lie along x
        Cyl("tool_handle", at + yaw * new Vector3(0, 0.009f, 0), yaw * flat, 0.016f, 0.11f, null, new Color(0.08f, 0.08f, 0.09f), 0.6f, 0.3f);
        Cyl("tool_bar", at + yaw * new Vector3(0.06f, 0.009f, 0), yaw * Quaternion.Euler(90f, 0, 0), 0.012f, 0.1f, null, Steel, 0.3f, 1f);
        foreach (float z in new[] { -0.05f, 0.05f })
            Cyl("tool_socket", at + yaw * new Vector3(0.06f, 0.011f, z), yaw * Quaternion.Euler(90f, 0, 0), 0.02f, 0.025f, null, Steel, 0.3f, 1f);
        Cyl("tool_socket", at + yaw * new Vector3(0.075f, 0.011f, 0), yaw * flat, 0.02f, 0.025f, null, Steel, 0.3f, 1f);
    }

    /// <summary>World bounds of the frame's canvas (the submesh whose texture is the "canvas" set).</summary>
    static Bounds? CanvasBounds(GameObject frame)
    {
        foreach (var r in frame.GetComponentsInChildren<MeshRenderer>())
        {
            var mf = r.GetComponent<MeshFilter>();
            var mats = r.sharedMaterials;
            for (int i = 0; i < mats.Length; i++)
            {
                var t = mats[i] != null ? mats[i].mainTexture : null;
                bool isCanvas = (t != null && t.name.Contains("canvas")) || (mats[i] != null && mats[i].name.ToLower().Contains("canvas"));
                if (!isCanvas || mf == null) continue;
                var v = mf.sharedMesh.vertices; var l2w = r.transform.localToWorldMatrix;
                var tris = mf.sharedMesh.GetTriangles(i);
                var b = new Bounds(l2w.MultiplyPoint3x4(v[tris[0]]), Vector3.zero);
                foreach (int k in tris) b.Encapsulate(l2w.MultiplyPoint3x4(v[k]));
                return b;
            }
        }
        return null;
    }

    /// <summary>
    /// A twin-tip snowboard, 1.5 m: length along y, top towards +z, base towards -z; rounded tips that turn up
    /// towards the top, a slight sidecut. One mesh per side (the top's mesh includes the edges).
    /// </summary>
    static Mesh SnowboardMesh(bool top)
    {
        const float L = 0.75f, Contact = 0.58f, Half = 0.125f, T = 0.006f;
        const int ny = 64, nx = 6;
        float HalfW(float y)
        {
            float t = Mathf.Abs(y);
            if (t <= Contact) return Half - 0.008f * (1f - (t / Contact) * (t / Contact));
            float u = Mathf.Clamp01((t - Contact) / (L - Contact));
            return Half * Mathf.Sqrt(Mathf.Max(0f, 1f - u * u * u));
        }
        float Lift(float y) { float t = Mathf.Abs(y); if (t <= Contact) return 0f; float u = (t - Contact) / (L - Contact); return 0.045f * u * u; }

        var v = new List<Vector3>(); var uv = new List<Vector2>(); var tri = new List<int>();
        float side = top ? T : -T;
        for (int j = 0; j <= ny; j++)
        {
            float y = -L + 2f * L * j / ny, w = HalfW(y), z = Lift(y) + side;
            for (int i = 0; i <= nx; i++)
            {
                float x = -w + 2f * w * i / nx;
                v.Add(new Vector3(x, y, z));
                uv.Add(new Vector2(x * 2f + 0.5f, (y + L) * 1.4f));
            }
        }
        for (int j = 0; j < ny; j++)
            for (int i = 0; i < nx; i++)
            {
                int a = j * (nx + 1) + i, b = a + 1, c = a + nx + 1, d = c + 1;
                if (top) { tri.Add(a); tri.Add(c); tri.Add(b); tri.Add(b); tri.Add(c); tri.Add(d); }
                else { tri.Add(a); tri.Add(b); tri.Add(c); tri.Add(b); tri.Add(d); tri.Add(c); }
            }
        if (top)
        {
            // Edges: a strip down each side from the top surface to the base.
            foreach (int edge in new[] { 0, nx })
            {
                int start = v.Count;
                for (int j = 0; j <= ny; j++)
                {
                    float y = -L + 2f * L * j / ny, w = HalfW(y) * (edge == 0 ? -1f : 1f), z = Lift(y);
                    v.Add(new Vector3(w, y, z + T)); uv.Add(new Vector2(0, y));
                    v.Add(new Vector3(w, y, z - T)); uv.Add(new Vector2(0.01f, y));
                }
                for (int j = 0; j < ny; j++)
                {
                    int a = start + 2 * j, b = a + 1, c = a + 2, d = a + 3;
                    tri.Add(a); tri.Add(b); tri.Add(c); tri.Add(b); tri.Add(d); tri.Add(c);
                }
            }
        }
        var m = new Mesh { name = top ? "snowboard_top" : "snowboard_base" };
        m.SetVertices(v); m.SetUVs(0, uv); m.SetTriangles(tri, 0);
        m.RecalculateNormals(); m.RecalculateBounds();
        return m;
    }

    // ---- light probes for the slots ----------------------------------------------------------------------

    static readonly string[] ShNames = { "unity_SHAr", "unity_SHAg", "unity_SHAb", "unity_SHBr", "unity_SHBg", "unity_SHBb", "unity_SHC" };

    /// <summary>After the main bake: each slot's probe, in the form Unity's ShadeSH9 uses (7 x float4).</summary>
    static void CaptureProbes()
    {
        var lp = LightmapSettings.lightProbes;
        if (lp == null || lp.count == 0) { Debug.LogWarning("OlliVR: no light probes baked; skate props will be dark"); return; }
        var pos = lp.positions; var sh = lp.bakedProbes;
        var mpb = new MaterialPropertyBlock();
        foreach (var s in slots)
        {
            int best = 0; float bd = float.MaxValue;
            for (int i = 0; i < pos.Length; i++) { float d = (pos[i] - s.ProbeAt).sqrMagnitude; if (d < bd) { bd = d; best = i; } }
            s.Sh = ShaderSH(sh[best], mpb, s == slots[0]);
        }
    }

    static float[] ShaderSH(SphericalHarmonicsL2 sh, MaterialPropertyBlock mpb, bool log)
    {
        // Unity's own conversion (the one it uses for renderers lit by probes).
        var outv = new float[28];
        bool ok = true;
        mpb.Clear();
        mpb.CopySHCoefficientArraysFrom(new[] { sh });
        for (int k = 0; k < 7 && ok; k++)
        {
            var arr = mpb.GetVectorArray(ShNames[k]);
            if (arr == null || arr.Length == 0) { ok = false; break; }
            outv[4 * k] = arr[0].x; outv[4 * k + 1] = arr[0].y; outv[4 * k + 2] = arr[0].z; outv[4 * k + 3] = arr[0].w;
        }
        // The same by hand (as in the scriptable pipelines): normalise, then pack.
        var man = new float[28];
        float[] ks = { 0.282095f, -0.488603f, 0.488603f, -0.488603f, 1.092548f, -1.092548f, 0.315392f, -1.092548f, 0.546274f };
        var c = new float[3, 9];
        for (int ch = 0; ch < 3; ch++) for (int i = 0; i < 9; i++) c[ch, i] = sh[ch, i] * ks[i];
        for (int ch = 0; ch < 3; ch++)
        {
            man[4 * ch] = c[ch, 3]; man[4 * ch + 1] = c[ch, 1]; man[4 * ch + 2] = c[ch, 2]; man[4 * ch + 3] = c[ch, 0] - c[ch, 6];
            man[12 + 4 * ch] = c[ch, 4]; man[12 + 4 * ch + 1] = c[ch, 5]; man[12 + 4 * ch + 2] = c[ch, 6] * 3f; man[12 + 4 * ch + 3] = c[ch, 7];
        }
        man[24] = c[0, 8]; man[25] = c[1, 8]; man[26] = c[2, 8]; man[27] = 1f;
        if (log) Debug.Log($"OlliVR: probe SH (Unity) {(ok ? string.Join(" ", outv.Take(12).Select(f => f.ToString("0.000"))) : "unavailable")} | (manual) {string.Join(" ", man.Take(12).Select(f => f.ToString("0.000")))}");
        return ok ? outv : man;
    }

    [System.Serializable] class XProp
    {
        public string name, kind; public List<string> keys;
        public float px, py, pz, rx, ry, rz, rw, size, w, h;
        public float[] sh;
    }

    static List<XProp> ExportProps() => slots.Select(s => new XProp
    {
        name = s.Name, kind = s.Kind, keys = s.Keys.ToList(),
        px = s.Pos.x, py = s.Pos.y, pz = s.Pos.z, rx = s.Rot.x, ry = s.Rot.y, rz = s.Rot.z, rw = s.Rot.w,
        size = s.Size, w = s.W, h = s.H, sh = s.Sh ?? new float[28],
    }).ToList();
}
