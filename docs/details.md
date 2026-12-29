# OlliOlli World VR in detail

## Settings
They live in `BepInEx\config\olliolliworld.vr.cfg`, which is created on first launch.

| Setting | Default | What it does |
|---|---|---|
| `ScreenDistance` | 2.0 | Distance to the screen, in metres. |
| `ScreenScale` | 1.0 | Screen size. At 1.0 the screen covers exactly the game camera's field of view. |
| `ScreenHeightOffset` | 0 | Raise (+) or lower (−) the screen, in metres. |
| `RecenterKey` | F8 | Keyboard key that recenters the screen. |
| `DepthStrength` | 1.0 | Eye separation multiplier. Higher gives deeper 3D, 0 is flat. |
| `ConvergenceDistance` | 0 (auto) | Game-world distance that sits on the screen surface. Auto follows the skater, with a raycast through the view centre as fallback. |
| `HeadCoupled` | 1.0 | Fish-tank effect strength. 0 gives a fixed viewpoint, like a plain 3D TV. |
| `AmbientGlow` | 1.0 | Strength of the TV's light on the wall behind it and in the room. 0 turns it off. |
| `VRControllers` | true | Use the VR controllers as a gamepad. Rebind them in SteamVR's controller settings. |
| `ShowControllers` | true | Show the controllers in the room. |
| `ControllerModel` | auto | Which controllers to show. `auto` picks the ones you hold. |
| `UncapFramerate` | true | Turns off the game's vsync and frame cap so SteamVR paces the frames. |
| `ReplaceTAA` | true | Replaces TAA with FXAA. |
| `DisabledEffects` | MotionBlur | Comma-separated post-processing effects to turn off, for example `MotionBlur,DepthOfField,Vignette`. |
| `FlipVertical` | true | Toggle this if the screen is upside down. |
| `VerboseLogging` | false | Logs camera, render and convergence diagnostics. |

## Button layouts
The VR controllers are laid out as a gamepad. Quest, Rift, Pico and Vive Focus controllers have no free menu button: hold the left stick in for start (pause) and the right stick for select. On the PlayStation VR2 controllers those are Options and Create; on the Vive Cosmos ones the menu button on the left controller, and holding the right stick in. On the HTC Vive the left trackpad is the left stick, and the right one is A, B, X and Y (press it at the bottom, right, left or top).

## Troubleshooting
- **Nothing in the headset:** check `BepInEx\LogOutput.log` for lines starting with `OlliVR`. The mod keeps retrying to connect to SteamVR every few seconds, so starting SteamVR after the game also works.
- **Screen in the wrong place:** recenter with F8, or hold L3 + R3.
- **Too much or too little depth:** lower or raise `DepthStrength`. If the fish-tank effect feels uncomfortable, set `HeadCoupled` to 0.
- **Screenshots for bug reports:** create an empty file `BepInEx\OlliVR_capture.trigger`. The mod saves `BepInEx\OlliVR_capture_Stereo.png` within a second, plus views of the room (`OlliVR_capture_Room*.png`).
- **You already use BepInEx in this game:** the release zip includes an unmodified BepInEx 6.0.0-be.793 (IL2CPP, win-x64). Extracting it replaces your BepInEx core files with that version. Your other plugins and settings stay.

## Building from source
1. Install the [release zip](../../../releases) and run the game once, so BepInEx generates its interop assemblies.
2. Install the [.NET SDK](https://dotnet.microsoft.com/download) (6.0 or newer), clone this repo and build it:
   ```powershell
   dotnet build -c Release -p:GameDir="C:\Program Files (x86)\Steam\steamapps\common\OlliOlli World"
   ```
   The build compiles against the game's BepInEx interop assemblies. It copies `OlliVR.dll` and `openvr_api.dll` (from your SteamVR install) into `BepInEx\plugins\OlliVR\`. If SteamVR is not in the default Steam library, add `-p:SteamVRDir="<path to SteamVR>"`. Add `-p:Deploy=false` to build without copying, for example while the game is running.

## How it works
- The game keeps its cameras disabled and renders them by hand. The mod records, through `Camera.onPreCull`, which cameras rendered to the monitor each frame.
- At the end of each frame it renders those cameras again, once per eye. Each eye gets a generalised off-axis projection: the eye's real position, from SteamVR, looks through the screen rectangle. The screen maps to the game's image plane at the convergence distance, so objects at that distance sit on the screen surface.
- The screen's size and window come from the game camera's actual projection. Cinemachine frames the skater left of centre with `Camera.lensShift`, and the mod applies that shift to each eye's window as well.
- The game uses its own scriptable render pipeline (`Roll7.NoComplyRenderer`). A camera render there replaces its whole target and drops alpha, so nothing can be drawn over an eye image afterwards. Instead, the game's screen-space UI moves to the mod's orthographic UI camera, laid out exactly like overlay mode. Each eye image is placed as a full-screen background behind the UI, so a single UI render produces "eye + UI".
- Both eyes are combined into one side-by-side texture and shown on a SteamVR overlay with the `SideBySide_Parallel` flag. The room is submitted as the scene layer behind it, with frame pacing on Unity's render thread so the game never blocks on SteamVR.
- The shack and the controllers are modelled by scripts in Blender (`blender/`), with the light baked into masks, and packed with Unity into `shaders/ollivr_toon`. A shader draws them in three hard tones with ink lines that keep their width at any distance. See [dev-capture.md](dev-capture.md).

## Known issues
- Some shadows shimmer slightly in the headset.
