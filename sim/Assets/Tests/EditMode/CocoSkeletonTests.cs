using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;

namespace FestPulse.Sim.Tests
{
    // COCO-17 keypoints from a Unity Humanoid skeleton (docs/architecture.md section 11).
    public class CocoSkeletonTests
    {
        // Every bone at a distinct, recognisable position: x = (int)bone.
        static Vector3 FakeBone(HumanBodyBones bone) => new Vector3((int)bone, 0f, 0f);

        static readonly HeadOffsets Offsets = new HeadOffsets(
            nose: new Vector3(0f, 0f, 0.1f),
            leftEye: new Vector3(-0.03f, 0.03f, 0.08f), rightEye: new Vector3(0.03f, 0.03f, 0.08f),
            leftEar: new Vector3(-0.08f, 0f, 0f), rightEar: new Vector3(0.08f, 0f, 0f));

        [Test]
        public void BodyKeypointsFollowCocoOrderAndThePersonsOwnLeft()
        {
            var kp = CocoSkeleton.Keypoints(FakeBone, Vector3.zero, Quaternion.identity, Offsets);

            Assert.That(kp.Length, Is.EqualTo(17));
            Assert.That(kp[5], Is.EqualTo(FakeBone(HumanBodyBones.LeftUpperArm)));    // left shoulder
            Assert.That(kp[6], Is.EqualTo(FakeBone(HumanBodyBones.RightUpperArm)));   // right shoulder
            Assert.That(kp[7], Is.EqualTo(FakeBone(HumanBodyBones.LeftLowerArm)));    // left elbow
            Assert.That(kp[8], Is.EqualTo(FakeBone(HumanBodyBones.RightLowerArm)));
            Assert.That(kp[9], Is.EqualTo(FakeBone(HumanBodyBones.LeftHand)));        // left wrist
            Assert.That(kp[10], Is.EqualTo(FakeBone(HumanBodyBones.RightHand)));
            Assert.That(kp[11], Is.EqualTo(FakeBone(HumanBodyBones.LeftUpperLeg)));   // left hip
            Assert.That(kp[12], Is.EqualTo(FakeBone(HumanBodyBones.RightUpperLeg)));
            Assert.That(kp[13], Is.EqualTo(FakeBone(HumanBodyBones.LeftLowerLeg)));   // left knee
            Assert.That(kp[14], Is.EqualTo(FakeBone(HumanBodyBones.RightLowerLeg)));
            Assert.That(kp[15], Is.EqualTo(FakeBone(HumanBodyBones.LeftFoot)));       // left ankle
            Assert.That(kp[16], Is.EqualTo(FakeBone(HumanBodyBones.RightFoot)));
        }

        [Test]
        public void FaceKeypointsAreHeadLocalOffsetsThatTurnWithTheHead()
        {
            var head = new Vector3(1f, 1.6f, 2f);
            var turnedRight = Quaternion.Euler(0f, 90f, 0f);  // head-local forward (+z) becomes world +x

            var kp = CocoSkeleton.Keypoints(FakeBone, head, turnedRight, Offsets);

            Assert.That(Vector3.Distance(kp[0], head + new Vector3(0.1f, 0f, 0f)), Is.LessThan(1e-5f));    // nose
            Assert.That(Vector3.Distance(kp[3], head + new Vector3(0f, 0f, 0.08f)), Is.LessThan(1e-5f));   // left ear
            Assert.That(Vector3.Distance(kp[4], head + new Vector3(0f, 0f, -0.08f)), Is.LessThan(1e-5f));  // right ear
        }
    }
}
