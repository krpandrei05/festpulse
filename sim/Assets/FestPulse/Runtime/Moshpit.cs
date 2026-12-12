using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The scripted moshpit: key M makes the crowd's moshers run in a circle inside the patch the
    /// spawner left free for them; M again and they stop and dance where they are. They start evenly
    /// spaced on the ring, so it can be repeated as often as wanted.
    /// </summary>
    public class Moshpit : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        [Tooltip("Running speed around the ring, m/s.")]
        public float Speed = 1.8f;
        public Key Trigger = Key.M;

        public bool Running { get; private set; }

        float _turned;  // radians run so far

        void Update()
        {
            if (Keyboard.current != null && Keyboard.current[Trigger].wasPressedThisFrame) Toggle();
            if (!Running) return;
            _turned += Speed / Crowd.PitRadius * Time.deltaTime;
            Place(true);
        }

        public void Toggle()
        {
            if (Crowd.Moshers.Count == 0) { Debug.LogError("[Moshpit] the crowd has no moshers"); return; }
            Running = !Running;
            foreach (var mosher in Crowd.Moshers) mosher.Mosh(Running, Speed);
            if (!Running) Place(false);
            Debug.Log($"[Moshpit] {(Running ? "starts" : "stops")} at t={Time.time:F1}");
        }

        /// <summary>Puts every mosher on the ring: facing along it while running, the centre after.</summary>
        void Place(bool running)
        {
            var centre = Crowd.PitCentreWorld;
            int count = Crowd.Moshers.Count;
            for (int i = 0; i < count; i++)
            {
                float angle = _turned + 2f * Mathf.PI * i / count;
                var out_ = new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle));
                var facing = running ? new Vector3(-out_.z, 0f, out_.x) : -out_;
                Crowd.Moshers[i].transform.SetPositionAndRotation(centre + out_ * Crowd.PitRadius,
                                                                  Quaternion.LookRotation(facing));
            }
        }
    }
}
