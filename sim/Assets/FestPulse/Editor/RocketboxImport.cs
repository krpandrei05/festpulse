using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// Import settings for the Microsoft Rocketbox assets fetched by sim/tools/fetch_rocketbox.py:
    /// avatars and clips as Humanoid, looping clips with the root baked so that only walks move
    /// the character (root motion), normal maps flagged, and only the "hipoly" LOD shown.
    /// Rocketbox's own FixRocketboxMaxImport.cs targets the built-in pipeline and is not used.
    /// </summary>
    public class RocketboxImport : AssetPostprocessor
    {
        public const string Root = "Assets/ThirdParty/Rocketbox/";

        bool IsRocketbox => assetPath.StartsWith(Root);
        bool IsAnimation => assetPath.StartsWith(Root + "Animations/");

        void OnPreprocessModel()
        {
            if (!IsRocketbox) return;
            var importer = (ModelImporter)assetImporter;
            importer.animationType = ModelImporterAnimationType.Human;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            importer.importAnimation = IsAnimation;
            importer.importCameras = false;
            importer.importLights = false;
        }

        void OnPreprocessAnimation()
        {
            if (!IsRocketbox || !IsAnimation) return;
            var importer = (ModelImporter)assetImporter;
            // Clips from the "xy" export walk forward (root motion on the ground); "static" ones stay put.
            bool walks = Path.GetFileName(assetPath).Contains("_walk_");
            importer.clipAnimations = importer.defaultClipAnimations.Select(clip =>
            {
                clip.loopTime = true;
                clip.lockRootRotation = true;      // bake heading changes into the pose
                clip.keepOriginalOrientation = true;
                clip.lockRootHeightY = true;       // bake bobbing into the pose
                clip.keepOriginalPositionY = true;
                clip.lockRootPositionXZ = !walks;  // only walks move the character
                clip.keepOriginalPositionXZ = true;
                return clip;
            }).ToArray();
        }

        void OnPreprocessTexture()
        {
            if (!IsRocketbox) return;
            var importer = (TextureImporter)assetImporter;
            if (assetPath.ToLowerInvariant().Contains("_normal"))
                importer.textureType = TextureImporterType.NormalMap;
            importer.maxTextureSize = 2048;
        }

        void OnPostprocessMeshHierarchy(GameObject root)
        {
            if (!IsRocketbox) return;
            var name = root.name.ToLowerInvariant();
            if (name.Contains("poly") && !name.Contains("hipoly"))
                root.SetActive(false);  // keep the "hipoly" LOD; midpoly/lowpoly stay for later crowd LODs
        }
    }

    /// <summary>
    /// One Animator controller per gender ("m", "f"), one state per clip and no transitions:
    /// PersonAgent picks a state with Animator.Play. State names are shared by both controllers.
    /// </summary>
    public static class RocketboxControllers
    {
        const string OutDir = "Assets/FestPulse/Animation";

        // state name -> clip file suffix (after "m_" / "f_")
        public static readonly (string state, string clip)[] States =
        {
            ("walk_a", "walk_neutral_01"), ("walk_b", "walk_neutral_02"),
            ("idle_a", "idle_neutral_01"), ("idle_b", "idle_look_around_01"),
            ("dance_a", "dancing_cool"), ("dance_b", "dancing_neutral"),
        };

        [MenuItem("FestPulse/Rocketbox/Build Animator Controllers")]
        public static void Build()
        {
            Directory.CreateDirectory(OutDir);
            foreach (var gender in new[] { "m", "f" })
            {
                var path = $"{OutDir}/Person_{gender}.controller";
                AssetDatabase.DeleteAsset(path);
                var controller = UnityEditor.Animations.AnimatorController.CreateAnimatorControllerAtPath(path);
                foreach (var (state, clip) in States)
                {
                    var fbx = $"{RocketboxImport.Root}Animations/{gender}_{clip}.max.fbx";
                    var motion = AssetDatabase.LoadAllAssetsAtPath(fbx).OfType<AnimationClip>()
                                              .FirstOrDefault(c => !c.name.StartsWith("__preview"));
                    if (motion == null) { Debug.LogError($"[Rocketbox] no clip in {fbx}"); continue; }
                    controller.AddMotion(motion).name = state;
                }
                Debug.Log($"[Rocketbox] {path}: {controller.layers[0].stateMachine.states.Length} states");
            }
            AssetDatabase.SaveAssets();
            MixamoImport.AddFallState();
        }
    }

    /// <summary>Creates HDRP/Lit materials for each Rocketbox avatar and remaps the FBX onto them.</summary>
    public static class RocketboxMaterials
    {
        const string OutDir = "Assets/FestPulse/Materials/Rocketbox";

        [MenuItem("FestPulse/Rocketbox/Build HDRP Materials")]
        public static void Build()
        {
            Directory.CreateDirectory(OutDir);
            var lit = Shader.Find("HDRP/Lit");
            foreach (var fbx in AssetDatabase.FindAssets("t:Model", new[] { RocketboxImport.Root + "Avatars" })
                                             .Select(AssetDatabase.GUIDToAssetPath))
            {
                var dir = Path.GetDirectoryName(fbx).Replace('\\', '/');
                var importer = (ModelImporter)AssetImporter.GetAtPath(fbx);
                var embedded = AssetDatabase.LoadAllAssetsAtPath(fbx).OfType<Material>().ToArray();
                foreach (var source in embedded)
                {
                    var part = PartOf(source.name);  // "body" | "head" | "opacity"
                    var color = FindTexture(dir, part + "_color");
                    var normal = FindTexture(dir, part + "_normal");
                    var path = $"{OutDir}/{Path.GetFileNameWithoutExtension(fbx)}_{part}.mat";
                    var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
                    if (mat == null) { mat = new Material(lit); AssetDatabase.CreateAsset(mat, path); }
                    mat.shader = lit;
                    mat.SetTexture("_BaseColorMap", color);
                    mat.SetTexture("_NormalMap", normal);
                    mat.SetFloat("_Smoothness", 0.3f);  // 3ds Max specular maps have no direct HDRP match
                    bool cutout = part == "opacity";    // hair, lashes: alpha-tested
                    HDMaterial.SetAlphaClipping(mat, cutout);
                    if (cutout) HDMaterial.SetAlphaCutoff(mat, 0.5f);
                    HDMaterial.ValidateMaterial(mat);
                    EditorUtility.SetDirty(mat);
                    importer.AddRemap(new AssetImporter.SourceAssetIdentifier(typeof(Material), source.name), mat);
                    Debug.Log($"[Rocketbox] {fbx}: {source.name} -> {path} (color: {color != null}, normal: {normal != null})");
                }
                importer.SaveAndReimport();
            }
            AssetDatabase.SaveAssets();
        }

        static string PartOf(string materialName)
        {
            var n = materialName.ToLowerInvariant();
            if (n.Contains("opacity") || n.Contains("hair")) return "opacity";
            if (n.Contains("head")) return "head";
            return "body";
        }

        static Texture2D FindTexture(string avatarDir, string suffix) =>
            AssetDatabase.FindAssets("t:Texture2D", new[] { avatarDir + "/Textures" })
                         .Select(AssetDatabase.GUIDToAssetPath)
                         .Where(p => Path.GetFileNameWithoutExtension(p).EndsWith(suffix))
                         .Select(AssetDatabase.LoadAssetAtPath<Texture2D>)
                         .FirstOrDefault();
    }
}
