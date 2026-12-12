using System.Collections.Generic;
using System.Linq;
using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;

namespace FestPulse.Sim.Tests
{
    // FrameLabeler turns one camera and a snapshot of people (Unity world space) into one
    // labels.jsonl frame (docs/architecture.md sections 4 and 11). Expected values are worked
    // out by hand from the pinhole model, not recomputed the way the code does.
    public class FrameLabelerTests
    {
        const float Tol = 0.01f;

        // 1280x720, fx = fy = 1000, principal point at the centre, 10 m up, looking along Unity +Z.
        static CameraSpec ForwardCamera() =>
            new CameraSpec(new Vector3(0f, 10f, 0f), Quaternion.identity, 1280, 720, 1000f, 1000f, 640f, 360f);

        static readonly Vector3 Ahead = new Vector3(0f, 10f, 20f);

        // A 1 m x 2 m x 0.4 m block of vertices centred 20 m ahead of the camera.
        static List<Vector3> BlockAround(Vector3 c)
        {
            var v = new List<Vector3>();
            foreach (var dx in new[] { -0.5f, 0.5f })
            foreach (var dy in new[] { -1f, 1f })
            foreach (var dz in new[] { -0.2f, 0.2f })
                v.Add(c + new Vector3(dx, dy, dz));
            return v;
        }

        static PersonSnapshot PersonAt(Vector3 c, int pid = 7)
        {
            var kp = Enumerable.Repeat(c, 17).ToArray();
            return new PersonSnapshot(pid, kp, pelvis: c, headCenter: c, vertices: BlockAround(c),
                                      posture: "upright", activity: "walking");
        }

        static FrameLabel Label(CameraSpec cam, params PersonSnapshot[] people) =>
            FrameLabeler.Label(cam, people, NoOcclusion.Instance);

        [Test]
        public void KeypointsProjectThroughThePinholeModel()
        {
            var person = PersonAt(Ahead);
            person.Keypoints[0] = new Vector3(0f, 12f, 20f);  // 2 m above: v = 360 - 1000 * 2 / 20
            person.Keypoints[5] = new Vector3(2f, 10f, 20f);  // 2 m right: u = 640 + 1000 * 2 / 20

            var kp = Label(ForwardCamera(), person).People.Single().Kp;

            Assert.That(kp[0][0], Is.EqualTo(640f).Within(Tol));
            Assert.That(kp[0][1], Is.EqualTo(260f).Within(Tol));
            Assert.That(kp[5][0], Is.EqualTo(740f).Within(Tol));
            Assert.That(kp[5][1], Is.EqualTo(360f).Within(Tol));
            Assert.That(kp[1][0], Is.EqualTo(640f).Within(Tol));
            Assert.That(kp[1][1], Is.EqualTo(360f).Within(Tol));
        }

        [Test]
        public void BoxIsTheExtentOfTheProjectedVertices()
        {
            // Nearest face at z = 19.8: half-width 1000 * 0.5 / 19.8 = 25.25 px, half-height 50.51 px.
            var bbox = Label(ForwardCamera(), PersonAt(Ahead)).People.Single().Bbox;

            Assert.That(bbox[0], Is.EqualTo(614.75f).Within(Tol));
            Assert.That(bbox[1], Is.EqualTo(309.49f).Within(Tol));
            Assert.That(bbox[2], Is.EqualTo(665.25f).Within(Tol));
            Assert.That(bbox[3], Is.EqualTo(410.51f).Within(Tol));
        }

        sealed class BlockedPoints : IOcclusion
        {
            readonly HashSet<Vector3> _blocked;
            public BlockedPoints(params Vector3[] blocked) { _blocked = new HashSet<Vector3>(blocked); }
            public bool IsOccluded(Vector3 camera, Vector3 point, int pid) => _blocked.Contains(point);
        }

        [Test]
        public void KeypointsOutsideTheImageOrBehindTheCameraHaveVis0()
        {
            var person = PersonAt(Ahead);
            person.Keypoints[3] = new Vector3(100f, 10f, 20f);  // u = 640 + 1000 * 100 / 20 = 5640
            person.Keypoints[4] = new Vector3(0f, 10f, -5f);    // behind the camera

            var kp = Label(ForwardCamera(), person).People.Single().Kp;

            Assert.That(kp[3], Is.EqualTo(new[] { 5640f, 360f, 0f }).Within(Tol));
            Assert.That(kp[4], Is.EqualTo(new[] { -1f, -1f, 0f }));
            Assert.That(kp[2][2], Is.EqualTo(2f));
        }

        [Test]
        public void OccludedKeypointsHaveVis1()
        {
            var person = PersonAt(Ahead);
            var wrist = new Vector3(0.3f, 10f, 20f);  // u = 640 + 1000 * 0.3 / 20 = 655
            person.Keypoints[9] = wrist;

            var kp = FrameLabeler.Label(ForwardCamera(), new[] { person }, new BlockedPoints(wrist)).People.Single().Kp;

            Assert.That(kp[9], Is.EqualTo(new[] { 655f, 360f, 1f }).Within(Tol));
        }

        [Test]
        public void VisibleFracIsTheShareOfVisibleKeypoints()
        {
            var person = PersonAt(Ahead);
            person.Keypoints[15] = new Vector3(100f, 10f, 20f);
            person.Keypoints[16] = new Vector3(100f, 10f, 20f);

            var label = Label(ForwardCamera(), person).People.Single();

            Assert.That(label.VisibleFrac, Is.EqualTo(15f / 17f).Within(1e-4f));
        }

        [Test]
        public void PeopleUnder5PercentVisibleAreLeftOut()
        {
            var person = PersonAt(Ahead);
            var labels = FrameLabeler.Label(ForwardCamera(), new[] { person }, new BlockedPoints(Ahead)).People;

            Assert.That(labels, Is.Empty);
        }

        [Test]
        public void BoxIsClippedToTheImage()
        {
            // Centre 12.8 m right: u = 640 + 1000 * 12.8 / 20 = 1280, the right edge.
            // Left edge of the block: x = 12.3 at z = 20.2, u = 640 + 1000 * 12.3 / 20.2 = 1248.91.
            var bbox = Label(ForwardCamera(), PersonAt(new Vector3(12.8f, 10f, 20f))).People.Single().Bbox;

            Assert.That(bbox[0], Is.EqualTo(1248.91f).Within(Tol));
            Assert.That(bbox[2], Is.EqualTo(1280f));
        }

        // q and -q are the same rotation.
        static void AssertSameRotation(float[] expected, float[] actual)
        {
            float dot = 0f;
            for (int i = 0; i < 4; i++) dot += expected[i] * actual[i];
            Assert.That(Mathf.Abs(dot), Is.EqualTo(1f).Within(1e-4f),
                        $"expected ±[{string.Join(", ", expected)}], got [{string.Join(", ", actual)}]");
        }

        [Test]
        public void PoseIsCameraToSiteWithOpenCvAxes_ForwardCamera()
        {
            // Unity (x, y, z) -> site (x, z, y). Camera x right = site +x, y down = site -z,
            // z forward = site +y: a -90 degree turn about site x.
            var cam = new CameraSpec(new Vector3(1f, 2f, 3f), Quaternion.identity, 1280, 720, 1000f, 1000f, 640f, 360f);

            var pose = Label(cam).Pose;

            Assert.That(pose.Position, Is.EqualTo(new[] { 1f, 3f, 2f }).Within(Tol));
            AssertSameRotation(new[] { -0.70711f, 0f, 0f, 0.70711f }, pose.Rotation);
        }

        [Test]
        public void PoseIsCameraToSiteWithOpenCvAxes_DroneLookingStraightDown()
        {
            // Pitched 90 degrees down: forward = site -z, image up = north so y down = site -y,
            // x right = site +x: a 180 degree turn about site x.
            var cam = new CameraSpec(new Vector3(0f, 65f, 0f), Quaternion.Euler(90f, 0f, 0f), 1280, 720, 1000f, 1000f, 640f, 360f);

            var pose = Label(cam).Pose;

            Assert.That(pose.Position, Is.EqualTo(new[] { 0f, 0f, 65f }).Within(Tol));
            AssertSameRotation(new[] { 1f, 0f, 0f, 0f }, pose.Rotation);
        }

        [Test]
        public void GroundIsThePelvisOnTheSiteGroundPlaneAndHeadIsItsPixel()
        {
            var c = new Vector3(3f, 10f, 20f);  // ground ignores height: site (x, y) = Unity (x, z)
            var person = new PersonSnapshot(7, Enumerable.Repeat(c, 17).ToArray(), pelvis: c,
                                            headCenter: new Vector3(0f, 12f, 20f), vertices: BlockAround(c),
                                            posture: "upright", activity: "idle");

            var label = Label(ForwardCamera(), person).People.Single();

            Assert.That(label.Ground, Is.EqualTo(new[] { 3f, 20f }).Within(Tol));
            Assert.That(label.Head, Is.EqualTo(new[] { 640f, 260f }).Within(Tol));
            Assert.That(label.Posture, Is.EqualTo("upright"));
            Assert.That(label.Activity, Is.EqualTo("idle"));
        }
    }
}
