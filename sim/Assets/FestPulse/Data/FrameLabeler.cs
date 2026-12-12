using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    /// <summary>
    /// A pinhole camera in Unity world space: pose plus intrinsics in pixels, no distortion
    /// (docs/architecture.md section 4). Unity camera axes: x right, y up, z forward.
    /// </summary>
    public readonly struct CameraSpec
    {
        public readonly Vector3 Position;
        public readonly Quaternion Rotation;
        public readonly int Width, Height;
        public readonly float Fx, Fy, Cx, Cy;

        public CameraSpec(Vector3 position, Quaternion rotation, int width, int height,
                          float fx, float fy, float cx, float cy)
        {
            Position = position; Rotation = rotation; Width = width; Height = height;
            Fx = fx; Fy = fy; Cx = cx; Cy = cy;
        }

        /// <summary>Pixel of a world point; false if the point is not in front of the camera.</summary>
        public bool TryProject(Vector3 world, out Vector2 pixel)
        {
            var c = Quaternion.Inverse(Rotation) * (world - Position);
            if (c.z <= 1e-4f) { pixel = default; return false; }
            pixel = new Vector2(Cx + Fx * c.x / c.z, Cy - Fy * c.y / c.z);  // image v grows downward
            return true;
        }
    }

    /// <summary>One person at one instant, sampled from the scene in Unity world space.</summary>
    public sealed class PersonSnapshot
    {
        public readonly int Pid;
        public readonly Vector3[] Keypoints;  // 17, COCO order
        public readonly Vector3 Pelvis;
        public readonly Vector3 HeadCenter;
        public readonly IReadOnlyList<Vector3> Vertices;  // skinned mesh, posed this frame
        public readonly string Posture;
        public readonly string Activity;

        public PersonSnapshot(int pid, Vector3[] keypoints, Vector3 pelvis, Vector3 headCenter,
                              IReadOnlyList<Vector3> vertices, string posture, string activity)
        {
            Pid = pid; Keypoints = keypoints; Pelvis = pelvis; HeadCenter = headCenter;
            Vertices = vertices; Posture = posture; Activity = activity;
        }
    }

    /// <summary>Whether something other than the person stands between the camera and a point.</summary>
    public interface IOcclusion
    {
        bool IsOccluded(Vector3 camera, Vector3 point, int pid);
    }

    public sealed class NoOcclusion : IOcclusion
    {
        public static readonly NoOcclusion Instance = new NoOcclusion();
        public bool IsOccluded(Vector3 camera, Vector3 point, int pid) => false;
    }

    public sealed class PersonLabel
    {
        public int Pid;
        public float[] Bbox;    // pixels x1 y1 x2 y2, clipped to the image
        public float VisibleFrac;  // share of the 17 keypoints in the image and not occluded
        public float[] Ground;  // site frame [x, y], metres
        public float[] Head;    // pixels [u, v], null if behind the camera
        public string Posture;
        public string Activity;
        public float[][] Kp;    // 17 x [u, v, vis]
    }

    public sealed class SitePose
    {
        public float[] Position;  // site [x, y, z]
        public float[] Rotation;  // camera-to-site [qx, qy, qz, qw], OpenCV camera axes
    }

    public sealed class FrameLabel
    {
        public SitePose Pose;
        public List<PersonLabel> People = new List<PersonLabel>();
    }

    /// <summary>Labels one frame of one camera (docs/architecture.md section 11).</summary>
    public static class FrameLabeler
    {
        public static FrameLabel Label(CameraSpec cam, IEnumerable<PersonSnapshot> people, IOcclusion occlusion)
        {
            var site = SiteFrame.ToSite(cam.Position);
            var frame = new FrameLabel
            {
                Pose = new SitePose
                {
                    Position = new[] { site.x, site.y, site.z },
                    Rotation = SiteFrame.CameraRotation(cam.Rotation),
                },
            };
            foreach (var p in people)
            {
                var label = LabelPerson(cam, p, occlusion);
                if (label != null) frame.People.Add(label);
            }
            return frame;
        }

        /// <summary>People with fewer visible keypoints than this are left out (section 11).</summary>
        public const float MinVisibleFrac = 0.05f;

        static PersonLabel LabelPerson(CameraSpec cam, PersonSnapshot p, IOcclusion occlusion)
        {
            var kp = new float[17][];
            int visible = 0;
            for (int i = 0; i < 17; i++)
            {
                var world = p.Keypoints[i];
                if (!cam.TryProject(world, out var px))
                {
                    kp[i] = new[] { -1f, -1f, 0f };  // behind the camera: off the image by construction
                    continue;
                }
                float vis = !Inside(cam, px) ? 0f : occlusion.IsOccluded(cam.Position, world, p.Pid) ? 1f : 2f;
                if (vis == 2f) visible++;
                kp[i] = new[] { px.x, px.y, vis };
            }
            float visibleFrac = visible / 17f;
            if (visibleFrac < MinVisibleFrac) return null;

            float x1 = float.MaxValue, y1 = float.MaxValue, x2 = float.MinValue, y2 = float.MinValue;
            foreach (var v in p.Vertices)
            {
                if (!cam.TryProject(v, out var px)) continue;
                x1 = Mathf.Min(x1, px.x); y1 = Mathf.Min(y1, px.y);
                x2 = Mathf.Max(x2, px.x); y2 = Mathf.Max(y2, px.y);
            }
            x1 = Mathf.Clamp(x1, 0f, cam.Width); x2 = Mathf.Clamp(x2, 0f, cam.Width);
            y1 = Mathf.Clamp(y1, 0f, cam.Height); y2 = Mathf.Clamp(y2, 0f, cam.Height);
            // Under 1 px on a side the box is a sliver at the image edge (it can round to zero width).
            if (x2 - x1 < 1f || y2 - y1 < 1f) return null;

            float[] head = cam.TryProject(p.HeadCenter, out var hp) ? new[] { hp.x, hp.y } : null;

            return new PersonLabel
            {
                Pid = p.Pid, Bbox = new[] { x1, y1, x2, y2 }, VisibleFrac = visibleFrac,
                Ground = SiteFrame.Ground(p.Pelvis), Head = head,
                Posture = p.Posture, Activity = p.Activity, Kp = kp,
            };
        }

        // Judged on the value as written (2 decimals), so "vis 0" never lands on an image edge.
        static bool Inside(CameraSpec cam, Vector2 px)
        {
            double u = System.Math.Round((double)px.x, 2), v = System.Math.Round((double)px.y, 2);
            return u >= 0 && u <= cam.Width && v >= 0 && v <= cam.Height;
        }
    }
}
