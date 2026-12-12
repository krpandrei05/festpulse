using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// A drone in the air: spins its rotors and, if it has radii, flies an elliptical loop at a
    /// constant height. It stays level and keeps its heading (a quadcopter can fly sideways), so a
    /// camera carried under it moves smoothly. With a Station set it leaves the loop, flies there
    /// and holds still until the station is cleared.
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

        [Tooltip("How fast it flies to a station and back to its loop, m/s.")]
        public float TransitSpeed = 9f;

        /// <summary>Where to hover instead of patrolling; null: patrol.</summary>
        public Vector3? Station { get; set; }

        /// <summary>Holding still at its station.</summary>
        public bool OnStation => Station is Vector3 s && (transform.position - s).sqrMagnitude < 0.01f;

        const float SpinDegPerS = 1900f;
        bool _away;  // left the loop and not yet back on it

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
            if (Flies)
            {
                var loop = At(Time.timeSinceLevelLoad);
                if (Station != null) _away = true;
                if (_away)
                {
                    var target = Station ?? loop;
                    transform.position = Vector3.MoveTowards(transform.position, target, TransitSpeed * Time.deltaTime);
                    if (Station == null && (transform.position - loop).sqrMagnitude < 0.04f) _away = false;
                }
                else transform.position = loop;
            }
            foreach (var rotor in Rotors) rotor.Rotate(0f, SpinDegPerS * Time.deltaTime, 0f, Space.Self);
        }
    }
}
