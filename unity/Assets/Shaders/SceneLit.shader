// OlliVR baked room: albedo x baked (directional) lightmap, normal and roughness maps, plus a box-projected
// reflection from the baked reflection probe. Drawn by the mod with Graphics.DrawMeshNow (outside Unity's
// pipelines), so every input is set explicitly. Positions are in room space; uv2 holds final lightmap coordinates.
// _Unlit = 1: emissive parts (lamp shades, fairy lights, sky) drawn as texture x vertex colour.
Shader "OlliVR/SceneLit"
{
    Properties
    {
        _MainTex ("Albedo", 2D) = "white" {}
        _BumpMap ("Normal", 2D) = "bump" {}
        _RoughMap ("Roughness", 2D) = "white" {}
        _Color ("Colour", Color) = (1,1,1,1)
        _Lightmap ("Lightmap (linear HDR)", 2D) = "black" {}
        _LightmapDir ("Lightmap direction", 2D) = "gray" {}
        _Probe ("Reflection probe", Cube) = "black" {}
        _Roughness ("Roughness", Range(0.02, 1)) = 0.6
        _Specular ("Reflection strength", Range(0, 2)) = 0.5
        _BumpScale ("Normal strength", Float) = 1
        _HasDir ("Directional lightmap", Float) = 0
        _HasRough ("Has roughness map", Float) = 0
        _Unlit ("Unlit", Float) = 0
        _Debug ("Debug view (1 albedo, 2 lightmap, 3 reflection)", Float) = 0
        _GlowTex ("Screen edge colours", 2D) = "black" {}
        _TvAvgTex ("Screen average colour", 2D) = "black" {}
        _TvMap ("TV light (baked)", 2D) = "black" {}
        _FireMap ("Fire light (baked)", 2D) = "black" {}
        _Exposure ("Exposure", Float) = 1
        _GammaSpace ("Gamma-space output", Float) = 0
    }
    SubShader
    {
        Tags { "Queue" = "Geometry" "RenderType" = "Opaque" }
        Pass
        {
            ZWrite On
            ZTest LEqual
            Cull Off
            Blend Off

            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 4.0
            #pragma only_renderers d3d11
            #include "UnityCG.cginc"

            sampler2D _MainTex, _BumpMap, _RoughMap, _Lightmap, _LightmapDir, _GlowTex, _TvAvgTex;
            float4 _TvCentre, _TvHalf;                 // live TV screen (room space), half size in xy
            float4 _FirePos, _FireCol;                 // fire light: xyz + falloff radius; colour + flicker amount
            float _GlowGain, _TvGain, _GlowFalloff;
            float4 _FlatLight;                         // w = 1: rgb is the light; w = 2: light probe (_SHA*/_SHB*/_SHC), for pieces without a lightmap
            float4 _SHAr, _SHAg, _SHAb, _SHBr, _SHBg, _SHBb, _SHC;   // baked light probe in ShadeSH9 form
            float _Cutoff;                             // > 0: alpha-tested (stickers)
            sampler2D _TvMap, _FireMap;                // TV-only and fire-only bakes in the lightmap layout
            float _HasLiveMaps, _TvMapGain, _FireMapScale;
            UNITY_DECLARE_TEXCUBE(_Probe);
            float4 _Color;
            float _Roughness, _Specular, _BumpScale, _HasDir, _HasRough, _Unlit, _Exposure, _GammaSpace, _Debug;
            float4 _ProbePos, _ProbeMin, _ProbeMax;   // room space
            float4 _OlliEye;                           // eye in room space

            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float2 uv : TEXCOORD0; float2 uv2 : TEXCOORD1; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float2 uv2 : TEXCOORD1; float3 p : TEXCOORD2; float3 n : TEXCOORD3; float4 col : COLOR; };

            v2f vert(appdata v)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.uv = v.uv; o.uv2 = v.uv2;
                o.p = v.vertex.xyz; o.n = v.normal; o.col = v.color;
                return o;
            }

            float3 BoxProject(float3 dir, float3 p)
            {
                float3 rbmax = (_ProbeMax.xyz - p) / dir;
                float3 rbmin = (_ProbeMin.xyz - p) / dir;
                float3 rb = dir > 0 ? rbmax : rbmin;
                float t = min(min(rb.x, rb.y), rb.z);
                return p + dir * t - _ProbePos.xyz;
            }

            float3x3 CotangentFrame(float3 n, float3 p, float2 uv)
            {
                float3 dp1 = ddx(p), dp2 = ddy(p);
                float2 duv1 = ddx(uv), duv2 = ddy(uv);
                float3 dp2perp = cross(dp2, n), dp1perp = cross(n, dp1);
                float3 t = dp2perp * duv1.x + dp1perp * duv2.x;
                float3 b = dp2perp * duv1.y + dp1perp * duv2.y;
                float invmax = rsqrt(max(max(dot(t, t), dot(b, b)), 1e-12));
                return float3x3(t * invmax, b * invmax, n);
            }

            float3 Encode(float3 c)
            {
                c *= _Exposure;
                c = saturate((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14));   // filmic (ACES fit)
                if (_GammaSpace > 0.5) c = pow(c, 1 / 2.2);
                return c;
            }

            float4 frag(v2f i, bool front : SV_IsFrontFace) : SV_Target
            {
                float4 tex = tex2D(_MainTex, i.uv);
                if (_Cutoff > 0) clip(tex.a - _Cutoff);
                float3 albedo = tex.rgb;
                if (_GammaSpace > 0.5) albedo = pow(albedo, 2.2);
                albedo *= _Color.rgb * i.col.rgb;
                if (_Unlit > 0.5) return float4(Encode(albedo * 2.0), 1);

                float3 ng = normalize(i.n);
                float3 v = normalize(_OlliEye.xyz - i.p);
                if (dot(ng, v) < 0) ng = -ng;                              // thin two-sided pieces
                float3 n = ng;
                if (_BumpScale > 0)
                {
                    float3 tn = UnpackNormal(tex2D(_BumpMap, i.uv));
                    tn.xy *= _BumpScale;
                    tn.z = sqrt(saturate(1 - dot(tn.xy, tn.xy)));
                    float3 nb = mul(tn, CotangentFrame(ng, i.p, i.uv));
                    if (dot(nb, nb) > 1e-6) n = normalize(nb);           // degenerate frames keep the surface normal
                }

                float3 light;
                if (_FlatLight.w > 1.5)
                {
                    // Baked light probe (Unity's ShadeSH9), evaluated with the per-pixel normal.
                    float4 n4 = float4(n, 1);
                    float3 x1 = float3(dot(_SHAr, n4), dot(_SHAg, n4), dot(_SHAb, n4));
                    float4 vB = n.xyzz * n.yzzx;
                    float3 x2 = float3(dot(_SHBr, vB), dot(_SHBg, vB), dot(_SHBb, vB));
                    light = max(0, x1 + x2 + _SHC.rgb * (n.x * n.x - n.y * n.y));
                }
                else light = _FlatLight.w > 0.5 ? _FlatLight.rgb : max(0, tex2D(_Lightmap, i.uv2).rgb);
                if (_HasDir > 0.5 && _FlatLight.w < 0.5)
                {
                    // Unity's directional lightmaps: dominant direction in rgb, directionality in a.
                    float4 d = tex2D(_LightmapDir, i.uv2);
                    // Unity's own decode (UnityStandardUtils): rgb - 0.5 is the direction scaled by directionality.
                    float half_lambert = dot(n, d.xyz - 0.5) + 0.5;
                    light *= max(0, half_lambert) / max(1e-4, d.w);
                }

                // ---- live light on top of the bake: the TV and the fire's flicker ----
                float3 live = 0;
                if (_TvHalf.x > 0)
                {
                    // Nearest point on the screen rectangle (it faces -z) and its spot in the screen image.
                    float3 q = float3(clamp(i.p.xy, _TvCentre.xy - _TvHalf.xy, _TvCentre.xy + _TvHalf.xy), _TvCentre.z);
                    float3 L = q - i.p;
                    float dq = max(length(L), 1e-3);
                    float3 l = L / dq;
                    if (i.p.z > _TvCentre.z - 0.02)
                    {
                        // Ambilight: the screen's edge colours spill onto the wall behind it and the floor below,
                        // fading with distance from the screen's edge.
                        float2 tuv = saturate((q.xy - _TvCentre.xy) / (2 * _TvHalf.xy) + 0.5);
                        float edge = length(max(abs(i.p.xy - _TvCentre.xy) - _TvHalf.xy, 0));
                        float fall = exp(-(edge + (i.p.z - _TvCentre.z) * 0.5) / _GlowFalloff);
                        live += tex2D(_GlowTex, tuv).rgb * fall * saturate(dot(n, l) * 0.7 + 0.3) * _GlowGain;
                    }
                    else
                    {
                        // The screen as an area light into the room, in its average colour.
                        float cosE = saturate(L.z / dq);
                        float att = 1 / (1 + dq * dq / 1.44);
                        float3 tvAvg = tex2D(_TvAvgTex, float2(0.5, 0.5)).rgb;
                        if (_HasLiveMaps > 0.5)   // baked "how much of the screen each texel sees", shadows included
                            live += tex2D(_TvMap, i.uv2).rgb * tvAvg * _TvMapGain;
                        else
                            live += tvAvg * cosE * saturate(dot(n, l)) * att * _TvGain;
                    }
                }
                if (_HasLiveMaps > 0.5)
                    live += tex2D(_FireMap, i.uv2).rgb * _FireMapScale;   // the baked fire (shadowed), scaled by the flicker
                else if (_FireCol.w != 0)
                {
                    // The fire's flicker (the steady part is baked): only out of the opening, which faces +x.
                    float3 Lf = _FirePos.xyz - i.p;
                    float df = max(length(Lf), 1e-3);
                    float3 lf = Lf / df;
                    float att = 1 / (1 + (df / _FirePos.w) * (df / _FirePos.w));
                    live += _FireCol.rgb * _FireCol.w * att * saturate(dot(n, lf)) * saturate(-lf.x * 3);
                }
                light = max(0, light + live);

                float rough = _HasRough > 0.5 ? saturate(_Roughness * tex2D(_RoughMap, i.uv).r * 1.25) : _Roughness;
                rough = max(rough, 0.05);
                float nv = saturate(dot(n, v));
                float3 r = reflect(-v, n);
                float mip = rough * (1.7 - 0.7 * rough) * 6.0;
                float3 refl = UNITY_SAMPLE_TEXCUBE_LOD(_Probe, BoxProject(r, i.p), mip).rgb;
                float f = (0.04 + 0.96 * pow(1 - nv, 5)) * (1 - rough) * (1 - rough);   // rough surfaces reflect a dim blur
                // Specular occlusion from the baked light: dim corners and shadowed undersides reflect little.
                float occ = saturate(dot(light, float3(0.33, 0.33, 0.33)) * 6);

                if (_Debug > 2.5) return float4(Encode(refl * f * _Specular * occ * 4), 1);
                if (_Debug > 1.5) return float4(Encode(light), 1);
                if (_Debug > 0.5) return float4(albedo, 1);
                return float4(Encode(albedo * light + refl * f * _Specular * occ), 1);
            }
            ENDCG
        }
    }
}
