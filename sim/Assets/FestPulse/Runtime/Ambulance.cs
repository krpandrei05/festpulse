using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The scripted ambulance: it waits at the start of its route, sets off a few seconds after the
    /// crowd's faller falls (or on key G), flashes its lights and stops at the end of the route.
    /// </summary>
    public class Ambulance : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        [Tooltip("World points from where it waits to where it stops.")]
        public Vector3[] Route = new Vector3[0];
        public float Speed = 12f;
        [Tooltip("Slower for the last metres, among people.")]
        public float ApproachSpeed = 4f;
        public float ApproachM = 30f;
        public float DispatchAfterFallS = 6f;
        public Key Trigger = Key.G;
        public Renderer[] LightsLeft = new Renderer[0], LightsRight = new Renderer[0];

        const float FlashHz = 3f, TurnDegPerS = 120f;

        float _left = -1f;  // metres still to drive; -1 while waiting
        float _dispatchedAt;

        public bool Dispatched => _left >= 0f;

        void Start() => Lights(false, false);

        public void Dispatch()
        {
            if (Dispatched || Route.Length < 2) return;
            _left = 0f;
            for (int i = 1; i < Route.Length; i++) _left += Vector3.Distance(Route[i - 1], Route[i]);
            _dispatchedAt = Time.time;
            Debug.Log($"[Ambulance] dispatched at t={Time.time:F1}, {_left:F0} m to drive");
        }

        void Update()
        {
            var faller = Crowd != null ? Crowd.Faller : null;
            bool keyed = Keyboard.current != null && Keyboard.current[Trigger].wasPressedThisFrame;
            if (keyed || (faller != null && faller.FellAt >= 0f && Time.time - faller.FellAt >= DispatchAfterFallS)) Dispatch();
            if (!Dispatched) return;

            bool phase = (int)((Time.time - _dispatchedAt) * FlashHz * 2f) % 2 == 0;
            Lights(phase, !phase);
            if (_left <= 0f) return;

            float speed = _left <= ApproachM ? ApproachSpeed : Speed;
            _left = Mathf.Max(0f, _left - speed * Time.deltaTime);
            var (position, heading) = At(_left);
            transform.position = position;
            transform.rotation = Quaternion.RotateTowards(transform.rotation, heading, TurnDegPerS * Time.deltaTime);
            if (_left <= 0f) Debug.Log($"[Ambulance] arrived at t={Time.time:F1}");
        }

        /// <summary>The place and heading with `left` metres of the route still ahead.</summary>
        public (Vector3, Quaternion) At(float left)
        {
            for (int i = Route.Length - 1; i > 0; i--)
            {
                var segment = Route[i] - Route[i - 1];
                float length = segment.magnitude;
                if (left <= length || i == 1)
                    return (Route[i] - segment * Mathf.Clamp01(left / length), Quaternion.LookRotation(segment));
                left -= length;
            }
            return (transform.position, transform.rotation);
        }

        void Lights(bool left, bool right)
        {
            foreach (var r in LightsLeft) r.enabled = left;
            foreach (var r in LightsRight) r.enabled = right;
        }
    }
}
