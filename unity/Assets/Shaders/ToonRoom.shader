// OlliVR toon room (built in blender/, see blender/bake.py): flat colours in three hard-edged tones, as in the game.
// Drawn by the mod with Graphics.DrawMeshNow, so every input is set explicitly. Positions are in room space;
// vertex colours are linear. Masks: R key light, G sunlight through the hatch, B occlusion, A sqrt(share of the TV seen).
Shader "OlliVR/ToonRoom"
{
    Properties
    {
        _MainTex ("Picture (props)", 2D) = "white" {}
        _Masks ("Baked light masks", 2D) = "white" {}
        _GlowTex ("Screen edge colours", 2D) = "black" {}
        _TvAvgTex ("Screen average colour", 2D) = "black" {}
        _Cutoff ("Cutoff", Float) = 0
        _Flat ("Unlit colours", Float) = 0
        _GammaSpace ("Gamma-space output", Float) = 0
    }
    CGINCLUDE
    #pragma target 4.0
    #pragma only_renderers d3d11
    #include "UnityCG.cginc"
    sampler2D _MainTex, _Masks, _GlowTex, _TvAvgTex;
    float4 _OlliEye, _SunDir, _Shade, _Base, _Lit, _TvCentre, _TvHalf, _InkCol;
    float4 _SunPart, _TvPart;
    float _Cutoff, _Flat, _GammaSpace, _GlowGain, _TvGain, _PropTone, _InkScale, _InkMin, _InkMax;

    float3 Encode(float3 c)
    {
        c = saturate(c);
        return _GammaSpace > 0.5 ? (c <= 0.0031308 ? c * 12.92 : 1.055 * pow(max(c, 1e-6), 1 / 2.4) - 0.055) : c;
    }
    float3 Decode(float3 c) { return _GammaSpace > 0.5 ? pow(max(c, 0), 2.2) : c; }

    // A hard edge at t, softened over about a pixel.
    float Edge(float v, float t) { float w = max(fwidth(v) * 0.7, 0.02); return smoothstep(t - w, t + w, v); }

    // The screen's light on a point: stepped rings of its edge colours on the wall behind it, its average in front.
    float3 TvLight(float3 p, float seen)
    {
        if (p.z > _TvCentre.z - 0.02)
        {
            float2 d = abs(p.xy - _TvCentre.xy) - _TvHalf.xy;
            float e = length(max(d, 0)) + max(p.z - _TvCentre.z - 0.62, 0);
            float2 uv = saturate((p.xy - _TvCentre.xy) / (2 * _TvHalf.xy) + 0.5);
            float w = max(fwidth(e), 0.002);
            float ring = 0.5 * (1 - smoothstep(0.17 - w, 0.17 + w, e)) + 0.3 * (1 - smoothstep(0.34 - w, 0.34 + w, e)) + 0.2 * (1 - smoothstep(0.56 - w, 0.56 + w, e));
            return Decode(tex2Dlod(_GlowTex, float4(uv, 0, 0)).rgb) * ring * _GlowGain;
        }
        return Decode(tex2Dlod(_TvAvgTex, float4(0.5, 0.5, 0, 0)).rgb) * seen * _TvGain;
    }
    ENDCG

    SubShader
    {
        Tags { "Queue" = "Geometry" "RenderType" = "Opaque" }
        ZWrite On
        ZTest LEqual
        Blend Off

        Pass   // 0: the room's surfaces
        {
            Name "SURFACE"
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float2 uv : TEXCOORD0; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float3 p : TEXCOORD1; float3 n : TEXCOORD2; float3 col : TEXCOORD3; };
            v2f vert(appdata v)
            {
                v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.p = v.vertex.xyz; o.n = v.normal; o.col = v.color.rgb;
                return o;
            }
            float4 frag(v2f i) : SV_Target
            {
                float4 m = tex2D(_Masks, i.uv);
                float form = Edge(dot(normalize(i.n), _SunDir.xyz), 0.12);
                float key = Edge(m.r, 0.5) * form, sun = Edge(m.g, 0.5) * form;
                float3 tone = lerp(lerp(_Shade.rgb, _Base.rgb, key), _Lit.rgb, sun) * (0.65 + 0.35 * m.b);
                tone += TvLight(i.p, m.a * m.a);
                if (_Flat > 0.5) tone = 1;
                return float4(Encode(i.col * tone), 1);
            }
            ENDCG
        }

        Pass   // 1: ink lines. The mesh holds the centre line; the normal is the way to push it out.
        {
            Name "INK"
            Cull Back
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float3 col : TEXCOORD0; };
            v2f vert(appdata v)
            {
                v2f o;
                float w = clamp(distance(v.vertex.xyz, _OlliEye.xyz) * _InkScale, _InkMin, _InkMax);
                o.pos = UnityObjectToClipPos(float4(v.vertex.xyz + v.normal * w, 1)); o.col = v.color.rgb;
                return o;
            }
            float4 frag(v2f i) : SV_Target { return float4(Encode(i.col), 1); }
            ENDCG
        }

        Pass   // 2: the game's own things (textured, no masks)
        {
            Name "PROP"
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float2 uv : TEXCOORD0; };
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float3 p : TEXCOORD1; float3 n : TEXCOORD2; };
            v2f vert(appdata v)
            {
                v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.uv; o.p = v.vertex.xyz; o.n = v.normal;
                return o;
            }
            float4 frag(v2f i) : SV_Target
            {
                float4 t = tex2D(_MainTex, i.uv);
                if (_Cutoff > 0) clip(t.a - _Cutoff);
                float3 n = normalize(i.n);
                float form = Edge(dot(n, _SunDir.xyz), 0.12);
                // In the shack's shadow the form still reads: a step between the two darker tones.
                float3 dark = lerp(_Shade.rgb, _Base.rgb, 0.35 + 0.3 * Edge(n.y, 0.3));
                float3 tone = lerp(dark, lerp(_Shade.rgb, _Base.rgb, form), _PropTone);
                return float4(Encode(Decode(t.rgb) * tone), 1);
            }
            ENDCG
        }

        Pass   // 3: outline of the game's things: the mesh grown a little, inside out
        {
            Name "PROPINK"
            Cull Front
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; };
            float4 vert(appdata v) : SV_POSITION
            {
                float w = clamp(distance(v.vertex.xyz, _OlliEye.xyz) * _InkScale, _InkMin, _InkMax);
                return UnityObjectToClipPos(float4(v.vertex.xyz + v.normal * w, 1));
            }
            float4 frag() : SV_Target { return float4(Encode(_InkCol.rgb), 1); }
            ENDCG
        }

        Pass   // 4: things in your hands (vertex colours). Sun and TV directions are in the part's own space.
        {
            Name "HELD"
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; float3 n : TEXCOORD0; float3 col : TEXCOORD1; };
            v2f vert(appdata v)
            {
                v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.n = v.normal; o.col = v.color.rgb;
                return o;
            }
            float4 frag(v2f i) : SV_Target
            {
                float3 n = normalize(i.n);
                float3 tone = lerp(_Shade.rgb, lerp(_Base.rgb, _Lit.rgb, 0.5), Edge(dot(n, _SunPart.xyz), 0.12));
                tone += Decode(tex2Dlod(_TvAvgTex, float4(0.5, 0.5, 0, 0)).rgb) * Edge(dot(n, _TvPart.xyz), 0.35) * _TvPart.w * _TvGain;
                return float4(Encode(i.col * tone), 1);
            }
            ENDCG
        }

        Pass   // 5: cuts the shape (with its outline) out of the TV picture, a layer SteamVR draws over the room
        {
            Name "CUTOUT"
            Cull Off
            ZTest Always
            ZWrite Off
            ColorMask A
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; };
            float4 vert(appdata v) : SV_POSITION
            {
                float w = clamp(distance(v.vertex.xyz, _OlliEye.xyz) * _InkScale, _InkMin, _InkMax);
                return UnityObjectToClipPos(float4(v.vertex.xyz + v.normal * w, 1));
            }
            float4 frag() : SV_Target { return 0; }
            ENDCG
        }
    }
}
