using System;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    /// <summary>
    /// Face points in the Head bone's local space, metres. A Humanoid skeleton has no nose or
    /// ear bones, so these are measured once on an avatar and scaled with it.
    /// </summary>
    public readonly struct HeadOffsets
    {
        public readonly Vector3 Nose, LeftEye, RightEye, LeftEar, RightEar;

        public HeadOffsets(Vector3 nose, Vector3 leftEye, Vector3 rightEye, Vector3 leftEar, Vector3 rightEar)
        {
            Nose = nose; LeftEye = leftEye; RightEye = rightEye; LeftEar = leftEar; RightEar = rightEar;
        }

        public HeadOffsets Scaled(float s) =>
            new HeadOffsets(Nose * s, LeftEye * s, RightEye * s, LeftEar * s, RightEar * s);
    }

    /// <summary>
    /// COCO-17 keypoints from a Unity Humanoid skeleton. "Left" is the person's own left in both.
    /// Order: nose, left/right eye, left/right ear, shoulders, elbows, wrists, hips, knees, ankles.
    /// </summary>
    public static class CocoSkeleton
    {
        // COCO indices 5..16 and the Humanoid bone at that joint (shoulder = upper-arm root, not clavicle).
        static readonly HumanBodyBones[] BodyBones =
        {
            HumanBodyBones.LeftUpperArm, HumanBodyBones.RightUpperArm,
            HumanBodyBones.LeftLowerArm, HumanBodyBones.RightLowerArm,
            HumanBodyBones.LeftHand, HumanBodyBones.RightHand,
            HumanBodyBones.LeftUpperLeg, HumanBodyBones.RightUpperLeg,
            HumanBodyBones.LeftLowerLeg, HumanBodyBones.RightLowerLeg,
            HumanBodyBones.LeftFoot, HumanBodyBones.RightFoot,
        };

        /// <param name="bonePosition">World position of a Humanoid bone (e.g. via Animator.GetBoneTransform).</param>
        public static Vector3[] Keypoints(Func<HumanBodyBones, Vector3> bonePosition,
                                          Vector3 headPosition, Quaternion headRotation, HeadOffsets face)
        {
            var kp = new Vector3[17];
            kp[0] = headPosition + headRotation * face.Nose;
            kp[1] = headPosition + headRotation * face.LeftEye;
            kp[2] = headPosition + headRotation * face.RightEye;
            kp[3] = headPosition + headRotation * face.LeftEar;
            kp[4] = headPosition + headRotation * face.RightEar;
            for (int i = 0; i < BodyBones.Length; i++)
                kp[5 + i] = bonePosition(BodyBones[i]);
            return kp;
        }
    }
}
