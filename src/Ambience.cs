using UnityEngine;
using UnityEngine.Rendering;
using Valve.VR;

namespace OlliVR
{
    /// <summary>
    /// The room around the virtual screen, rendered per eye as SteamVR's scene layer (the screen overlay is
    /// composited on top of it): the beach shack (ToonRoom) with the game's own skate gear (SkateProps) and your
    /// controllers (ToonHands).
    ///
    /// The game image is reduced to a tiny, temporally smoothed texture ("Ambilight") and to its average colour, which
    /// light the wall behind the TV and the room.
    /// </summary>
    internal class Ambience
    {
        public RenderTexture Left { get; private set; }
        public RenderTexture Right { get; private set; }

        static readonly Color ClearColor = new(0.02f, 0.02f, 0.026f, 1f);

        RenderTexture mipSource, glowRaw, glowSmooth, msaaL, msaaR, avgRaw, avgSmooth;
        Material texMat;
        readonly ToonRoom room = new();
        readonly SkateProps props = new();
        readonly ToonHands hands = new();
        Vector2 tvHalf;      // the TV its frame was built for
        static readonly Vector3 TvCentre = new(0, ToonRoom.TvY, ToonRoom.TvZ);
        Matrix4x4 projL, projR;
        Vector3 eyePosL, eyePosR;
        Quaternion eyeRotL = Quaternion.identity, eyeRotR = Quaternion.identity;
        bool ready;

        public bool Init()
        {
            int w = Mathf.Max(256, (int)(VRSession.EyeWidth * 0.75f));
            int h = Mathf.Max(256, (int)(VRSession.EyeHeight * 0.75f));
            // Eyes render into 4x MSAA targets, resolved into the plain textures SteamVR receives.
            msaaL = MakeRT("OlliVR_RoomL_MSAA", w, h, false, 24, 4);
            msaaR = MakeRT("OlliVR_RoomR_MSAA", w, h, false, 24, 4);
            Left = MakeRT("OlliVR_RoomL", w, h, false, 0);
            Right = MakeRT("OlliVR_RoomR", w, h, false, 0);
            Clear(Left, ClearColor); Clear(Right, ClearColor);

            mipSource = MakeRT("OlliVR_GlowMips", 256, 144, true, 0);
            glowRaw = MakeRT("OlliVR_GlowRaw", 24, 14, false, 0);
            glowSmooth = MakeRT("OlliVR_Glow", 24, 14, false, 0);
            // The screen's average colour (a 1x1 texture), for the light the TV throws into the room.
            avgRaw = MakeRT("OlliVR_ScreenAvgRaw", 1, 1, false, 0);
            avgSmooth = MakeRT("OlliVR_ScreenAvg", 1, 1, false, 0);
            Clear(avgSmooth, Color.black);
            Clear(glowSmooth, Color.black);
            mipSource.mipMapBias = 1.5f;

            var textured = Shader.Find("UI/Default");
            if (textured == null || !room.Load())
            {
                Plugin.L.LogWarning("Ambience: no room; plain backdrop.");
                return true; // textures still valid as a plain backdrop
            }
            texMat = TexturedMat(textured, CompareFunction.Always);

            // Far plane well past the view outside.
            projL = VRSession.GetEyeProjection(EVREye.Eye_Left, 0.05f, 3000f);
            projR = VRSession.GetEyeProjection(EVREye.Eye_Right, 0.05f, 3000f);
            VRSession.GetEyeToHead(EVREye.Eye_Left, out eyePosL, out eyeRotL);
            VRSession.GetEyeToHead(EVREye.Eye_Right, out eyePosR, out eyeRotR);
            ready = true;
            Plugin.L.LogInfo($"Ambience ready: {w}x{h} per eye.");
            return true;
        }

        static Material TexturedMat(Shader s, CompareFunction zTest)
        {
            var m = new Material(s) { hideFlags = HideFlags.HideAndDontSave };
            m.SetInt("unity_GUIZTestMode", (int)zTest);
            Object.DontDestroyOnLoad(m);
            return m;
        }

        static RenderTexture MakeRT(string name, int w, int h, bool mips, int depth, int msaa = 1)
        {
            var rt = new RenderTexture(w, h, depth, RenderTextureFormat.ARGB32)
            {
                name = name, hideFlags = HideFlags.HideAndDontSave, wrapMode = TextureWrapMode.Clamp,
                useMipMap = mips, autoGenerateMips = mips, filterMode = mips ? FilterMode.Trilinear : FilterMode.Bilinear,
                antiAliasing = msaa,
            };
            rt.Create();
            Object.DontDestroyOnLoad(rt);
            return rt;
        }

        static void Clear(RenderTexture rt, Color c)
        {
            var prev = RenderTexture.active;
            RenderTexture.active = rt;
            GL.Clear(true, true, c);
            RenderTexture.active = prev;
        }

        /// <summary>Reduces the finished screen image to the small, smoothed glow texture.</summary>
        public void UpdateGlow(RenderTexture screenImage)
        {
            if (!ready) return;
            Graphics.Blit(screenImage, mipSource);   // mips are generated on resolve
            Graphics.Blit(mipSource, glowRaw);       // minified blit samples a low mip: a soft average
            float k = 1f - Mathf.Exp(-Time.unscaledDeltaTime * 10f);
            DrawFullscreen(glowRaw, glowSmooth, k);
            Graphics.Blit(mipSource, avgRaw);        // a 1x1 target samples the smallest mips: the average
            DrawFullscreen(avgRaw, avgSmooth, 1f - Mathf.Exp(-Time.unscaledDeltaTime * 6f));
        }

        void DrawFullscreen(Texture src, RenderTexture dst, float alpha)
        {
            var prev = RenderTexture.active;
            RenderTexture.active = dst;
            GL.PushMatrix();
            GL.LoadOrtho();
            texMat.mainTexture = src;
            texMat.SetPass(0);
            GL.Begin(GL.QUADS);
            GL.Color(new Color(1f, 1f, 1f, alpha));
            GL.TexCoord2(0, 0); GL.Vertex3(0, 0, 0);
            GL.TexCoord2(0, 1); GL.Vertex3(0, 1, 0);
            GL.TexCoord2(1, 1); GL.Vertex3(1, 1, 0);
            GL.TexCoord2(1, 0); GL.Vertex3(1, 0, 0);
            GL.End();
            GL.PopMatrix();
            RenderTexture.active = prev;
        }

        // ---- per frame ----------------------------------------------------------------------------------

        /// <summary>
        /// Moves the controllers to this frame's pose and cuts them out of the TV picture where they are in front of it.
        /// Before the picture goes to SteamVR; the eyes are in screen space (metres, screen centre at 0, z towards the screen).
        /// </summary>
        public void UpdateHands(ScreenOverlays screen, Vector3 eyeL, Vector3 eyeR)
        {
            if (handsFailed) return;
            try
            {
                hands.Update(ready && Plugin.Cfg.ShowControllers.Value);
                hands.CutOut(room, screen, eyeL, eyeR);
            }
            catch (System.Exception e)
            {
                // The picture matters more than the controllers.
                handsFailed = true;
                hands.Update(false);
                Plugin.L.LogWarning("Controllers in the room stopped: " + e);
            }
        }

        /// <summary>Renders both eyes of the room for the given head pose and screen placement.</summary>
        public void Render(Vector3 hmdPos, Quaternion hmdRot, Vector3 originPos, Quaternion originRot,
                           ScreenOverlays screen)
        {
            if (!ready) return;
            float sw = screen.WidthMeters, sh = screen.HeightMeters;
            if (sw <= 0f || sh <= 0f) return;

            // Room frame: origin at the recentered head, axes of the recentered yaw. The shack is hung from the screen,
            // not from the real floor, so the TV always stands on its bench and the recentred head always sits at the
            // height the room was made for, whatever the real chair.
            screenCentre = new Vector3(0, Plugin.Cfg.ScreenHeightOffset.Value, Mathf.Max(0.3f, Plugin.Cfg.ScreenDistance.Value));
            screenHalf = new Vector2(sw / 2, sh / 2);
            frame = Matrix4x4.TRS(originPos, originRot, Vector3.one);
            frameRot = originRot;

            props.Build(room);
            if ((screenHalf - tvHalf).sqrMagnitude > 1e-6f)
            {
                tvHalf = screenHalf;
                room.BuildTv(TvCentre, tvHalf);
            }
            RenderEye(msaaL, hmdPos + hmdRot * eyePosL, hmdRot * eyeRotL, projL);
            msaaL.ResolveAntiAliasedSurface(Left);
            RenderEye(msaaR, hmdPos + hmdRot * eyePosR, hmdRot * eyeRotR, projR);
            msaaR.ResolveAntiAliasedSurface(Right);
        }

        bool handsFailed;
        Matrix4x4 frame = Matrix4x4.identity;
        Quaternion frameRot = Quaternion.identity;
        Vector3 screenCentre;
        Vector2 screenHalf;

        void RenderEye(RenderTexture rt, Vector3 eyePos, Quaternion eyeRot, Matrix4x4 proj)
        {
            var prev = RenderTexture.active;
            var view = View(eyePos, eyeRot);
            var model = frame * Matrix4x4.Translate(screenCentre - TvCentre);
            RenderTexture.active = rt;
            GL.Clear(true, true, ClearColor);
            GL.PushMatrix();
            GL.LoadProjectionMatrix(proj);
            GL.modelview = view;
            room.Draw(view, model, TvCentre, tvHalf, glowSmooth, avgSmooth, Mathf.Max(0f, Plugin.Cfg.AmbientGlow.Value));
            props.Draw(room, model);
            hands.Draw(room, view, frameRot);
            GL.PopMatrix();
            RenderTexture.active = prev;
        }

        static Matrix4x4 View(Vector3 eyePos, Quaternion eyeRot)
            => Matrix4x4.Scale(new Vector3(1f, 1f, -1f)) * Matrix4x4.TRS(eyePos, eyeRot, Vector3.one).inverse;

        /// <summary>Debug: renders the room from the recentered head position in several directions, and close-ups.</summary>
        public void CaptureViews(string dir, System.Action<RenderTexture, string> save, Texture screenImage)
        {
            if (!ready || tvHalf == Vector2.zero) return;
            var rt = MakeRT("OlliVR_RoomCapture", 1600, 1000, false, 24);
            var proj = Matrix4x4.Perspective(90f, 1.6f, 0.05f, 3000f);
            var origin = frame.MultiplyPoint3x4(Vector3.zero);
            foreach (var (name, yaw, pitch) in new[] { ("Left", -75f, 12f), ("Ahead", 0f, 12f), ("Right", 75f, 12f), ("Behind", 180f, 12f), ("Down", -35f, 55f) })
            {
                var rot = frameRot * Quaternion.Euler(pitch, yaw, 0f);
                RenderEye(rt, origin, rot, proj);
                DrawScreenForCapture(rt, origin, rot, proj, screenImage);
                save(rt, System.IO.Path.Combine(dir, $"OlliVR_capture_Room{name}.png"));
            }
            // Close-ups of the props and corners: target and eye in the shack's coordinates.
            foreach (var (name, target, eye) in new[] { ("Decks", new Vector3(-1.2f, 1.5f, -2.9f), new Vector3(-1.2f, 1.5f, -1.6f)), ("Door", new Vector3(0.6f, 0.7f, -2.8f), new Vector3(0.6f, 1.3f, -1.5f)),
                                                        ("Ramp", new Vector3(-3.2f, 1.5f, 1.1f), new Vector3(-1.8f, 1.6f, 0.8f)), ("Helmet", new Vector3(-1.9f, 1.1f, 2.1f), new Vector3(-1.2f, 1.4f, 0.9f)),
                                                        ("Floor", new Vector3(1.9f, 0.1f, 0.4f), new Vector3(0.9f, 1.1f, 0.0f)), ("Table", new Vector3(0f, 0.45f, 1.2f), new Vector3(0f, 1.1f, 0.6f)),
                                                        ("Locker", new Vector3(-2.95f, 0.8f, -2.4f), new Vector3(-2.0f, 1.2f, -1.2f)), ("Posters", new Vector3(3.4f, 1.6f, -2.1f), new Vector3(2.0f, 1.5f, -1.6f)),
                                                        ("Hatch", new Vector3(3.5f, 1.6f, 0.2f), new Vector3(2.0f, 1.45f, 0.2f)) })
            {
                RenderEye(rt, frame.MultiplyPoint3x4(eye + screenCentre - TvCentre), frameRot * Quaternion.LookRotation(target - eye, Vector3.up), proj);
                save(rt, System.IO.Path.Combine(dir, $"OlliVR_capture_Prop{name}.png"));
            }
            rt.Release();
            Object.Destroy(rt);
        }

        /// <summary>Debug capture only: the screen overlay is composited by SteamVR, so draw it in for the picture.</summary>
        void DrawScreenForCapture(RenderTexture rt, Vector3 eyePos, Quaternion eyeRot, Matrix4x4 proj, Texture img)
        {
            if (img == null) return;
            var prev = RenderTexture.active;
            RenderTexture.active = rt;
            GL.PushMatrix();
            GL.LoadProjectionMatrix(proj);
            GL.modelview = View(eyePos, eyeRot) * frame;
            texMat.mainTexture = img;
            texMat.SetPass(0);
            var a = screenCentre - (Vector3)screenHalf; var b = screenCentre + (Vector3)screenHalf;
            GL.Begin(GL.QUADS);
            GL.Color(Color.white);
            GL.TexCoord2(0, 0); GL.Vertex3(a.x, a.y, a.z);
            GL.TexCoord2(0, 1); GL.Vertex3(a.x, b.y, a.z);
            GL.TexCoord2(0.5f, 1); GL.Vertex3(b.x, b.y, a.z);
            GL.TexCoord2(0.5f, 0); GL.Vertex3(b.x, a.y, a.z);
            GL.End();
            GL.PopMatrix();
            RenderTexture.active = prev;
        }
    }
}
