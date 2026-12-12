using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// A drone in the air: spins its rotors and, if it has radii, flies an elliptical loop at a
    /// constant height. It stays level and keeps its heading (a quadcopter can fly sideways), so a
    /// camera carried under it moves smoothly.
    /// </summary>
    public class DronePatrol : MonoBehaviour
    {
        [Tooltip("Centre of the loop, world space.")]
        public Vector3 Centre;
        [Tooltip("Half axes of the loop (metres) along the x and z of AxisYawDeg; zero: hover in place.")]
        public Vector2 Radii;
        public float AxisYawDeg;
        [Tooltip("Average speed along the loop, m/s.")]
        public float Speed = 2f;
        [Tooltip("Where on the loop the drone starts, 0..1.")]
        [Range(0f, 1f)] public float Phase;
        public Transform[] Rotors = new Transform[0];

        const float SpinDegPerS = 1900f;

        public bool Flies => Radii.sqrMagnitude > 0f && Speed > 0f;

        /// <summary>The place on the loop `seconds` after the start.</summary>
        public Vector3 At(float seconds)
        {
            // Ramanujan's approximation of the ellipse's length.
            float a = Radii.x, b = Radii.y;
            float length = Mathf.PI * (3f * (a + b) - Mathf.Sqrt((3f * a + b) * (a + 3f * b)));
            float angle = 2f * Mathf.PI * (Phase + seconds * Speed / length);
            var offset = new Vector3(a * Mathf.Cos(angle), 0f, b * Mathf.Sin(angle));
            return Centre + Quaternion.Euler(0f, AxisYawDeg, 0f) * offset;
        }

        void Update()
        {
            if (Flies) transform.position = At(Time.timeSinceLevelLoad);
            foreach (var rotor in Rotors) rotor.Rotate(0f, SpinDegPerS * Time.deltaTime, 0f, Space.Self);
        }
    }
}
