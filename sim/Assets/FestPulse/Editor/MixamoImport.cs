using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// Mixamo clips (FBX for Unity, without skin; git-ignored) as Humanoid, so they retarget onto
    /// the Rocketbox avatars. Everything is baked into the pose: the clip plays once, holds its last
    /// pose and does not move the character's transform.
    /// </summary>
    public class MixamoImport : AssetPostprocessor
    {
        public const string Root = "Assets/ThirdParty/Mixamo/";
        public const string FallClip = Root + "X Bot@Falling Back Death.fbx";

        void OnPreprocessModel()
        {
            if (!assetPath.StartsWith(Root)) return;
            var importer = (ModelImporter)assetImporter;
            importer.animationType = ModelImporterAnimationType.Human;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            importer.importCameras = false;
            importer.importLights = false;
        }

        void OnPreprocessAnimation()
        {
            if (assetPath != FallClip) return;
            var importer = (ModelImporter)assetImporter;
            importer.clipAnimations = importer.defaultClipAnimations.Select(clip =>
            {
                clip.name = "fall_back";
                clip.loopTime = false;
                clip.lockRootRotation = true;
                clip.keepOriginalOrientation = true;
                clip.lockRootHeightY = true;
                clip.keepOriginalPositionY = false;
                clip.heightFromFeet = true;
                clip.lockRootPositionXZ = true;
                clip.keepOriginalPositionXZ = true;
                return clip;
            }).ToArray();
        }

        /// <summary>Adds the state "fall" to the person controllers, keeping their asset ids.</summary>
        [MenuItem("FestPulse/Mixamo/Add Fall State")]
        public static void AddFallState()
        {
            var clip = File.Exists(FallClip)
                ? AssetDatabase.LoadAllAssetsAtPath(FallClip).OfType<AnimationClip>()
                               .FirstOrDefault(c => !c.name.StartsWith("__preview"))
                : null;
            if (clip == null)
            {
                Debug.LogError($"[Mixamo] no clip in {FallClip}: download it from mixamo.com (FBX for Unity, without skin)");
                return;
            }
            foreach (var gender in new[] { "m", "f" })
            {
                var path = $"Assets/FestPulse/Animation/Person_{gender}.controller";
                var controller = AssetDatabase.LoadAssetAtPath<AnimatorController>(path);
                var machine = controller.layers[0].stateMachine;
                var state = machine.states.Select(s => s.state).FirstOrDefault(s => s.name == "fall")
                            ?? machine.AddState("fall");
                state.motion = clip;
                EditorUtility.SetDirty(controller);
                Debug.Log($"[Mixamo] {path}: state fall -> {clip.name} ({clip.length:F1} s)");
            }
            AssetDatabase.SaveAssets();
        }
    }
}
