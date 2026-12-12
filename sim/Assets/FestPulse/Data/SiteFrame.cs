using System;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    /// <summary>
    /// The only place that converts Unity coordinates to the site frame (docs/architecture.md
    /// section 4). Unity is left-handed Y-up; the site frame is right-handed, x east, y north,
    /// z up, metres: site = (unity.x, unity.z, unity.y). Camera poses follow OpenCV axes
    /// (x right, y down, z forward) and are camera-to-site transforms.
    /// </summary>
    public static class SiteFrame
    {
        public static Vector3 ToSite(Vector3 unity) => new Vector3(unity.x, unity.z, unity.y);

        public static Vector3 ToUnity(double x, double y, double z = 0) => new Vector3((float)x, (float)z, (float)y);

        public static float[] Ground(Vector3 unity) => new[] { unity.x, unity.z };

        /// <summary>Camera-to-site rotation as [qx, qy, qz, qw], OpenCV camera axes.</summary>
        public static float[] CameraRotation(Quaternion unityCameraRotation)
        {
            // Columns: each OpenCV camera axis expressed in site coordinates.
            var x = ToSite(unityCameraRotation * Vector3.right);
            var y = ToSite(unityCameraRotation * Vector3.down);  // OpenCV y points down the image
            var z = ToSite(unityCameraRotation * Vector3.forward);
            return FromMatrix(x.x, y.x, z.x,
                              x.y, y.y, z.y,
                              x.z, y.z, z.z);
        }

        // Rotation matrix (row-major) to unit quaternion [qx, qy, qz, qw], right-handed.
        static float[] FromMatrix(double m00, double m01, double m02,
                                  double m10, double m11, double m12,
                                  double m20, double m21, double m22)
        {
            double qx, qy, qz, qw;
            double trace = m00 + m11 + m22;
            if (trace > 0)
            {
                double s = Math.Sqrt(trace + 1.0) * 2;
                qw = 0.25 * s; qx = (m21 - m12) / s; qy = (m02 - m20) / s; qz = (m10 - m01) / s;
            }
            else if (m00 > m11 && m00 > m22)
            {
                double s = Math.Sqrt(1.0 + m00 - m11 - m22) * 2;
                qw = (m21 - m12) / s; qx = 0.25 * s; qy = (m01 + m10) / s; qz = (m02 + m20) / s;
            }
            else if (m11 > m22)
            {
                double s = Math.Sqrt(1.0 + m11 - m00 - m22) * 2;
                qw = (m02 - m20) / s; qx = (m01 + m10) / s; qy = 0.25 * s; qz = (m12 + m21) / s;
            }
            else
            {
                double s = Math.Sqrt(1.0 + m22 - m00 - m11) * 2;
                qw = (m10 - m01) / s; qx = (m02 + m20) / s; qy = (m12 + m21) / s; qz = 0.25 * s;
            }
            return new[] { (float)qx, (float)qy, (float)qz, (float)qw };
        }
    }
}
