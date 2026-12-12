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
        public const string PunchClip = Root + "X Bot@Punching.fbx";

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
            if (assetPath != FallClip && assetPath != PunchClip) return;
            bool punch = assetPath == PunchClip;
            var importer = (ModelImporter)assetImporter;
            importer.clipAnimations = importer.defaultClipAnimations.Select(clip =>
            {
                clip.name = punch ? "punching" : "fall_back";
                clip.loopTime = punch;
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

        /// <summary>Adds the states "fall" and "punch" to the person controllers, keeping their asset ids.</summary>
        [MenuItem("FestPulse/Mixamo/Add Fall State")]
        public static void AddFallState()
        {
            AddState("fall", FallClip);
            AddState("punch", PunchClip);
        }

        static void AddState(string stateName, string file)
        {
            var clip = File.Exists(file)
                ? AssetDatabase.LoadAllAssetsAtPath(file).OfType<AnimationClip>()
                               .FirstOrDefault(c => !c.name.StartsWith("__preview"))
                : null;
            if (clip == null)
            {
                Debug.LogError($"[Mixamo] no clip in {file}: download it from mixamo.com (FBX for Unity, without skin)");
                return;
            }
            foreach (var gender in new[] { "m", "f" })
            {
                var path = $"Assets/FestPulse/Animation/Person_{gender}.controller";
                var controller = AssetDatabase.LoadAssetAtPath<AnimatorController>(path);
                var machine = controller.layers[0].stateMachine;
                var state = machine.states.Select(s => s.state).FirstOrDefault(s => s.name == stateName)
                            ?? machine.AddState(stateName);
                state.motion = clip;
                EditorUtility.SetDirty(controller);
                Debug.Log($"[Mixamo] {path}: state {stateName} -> {clip.name} ({clip.length:F1} s)");
            }
            AssetDatabase.SaveAssets();
        }
    }
}
