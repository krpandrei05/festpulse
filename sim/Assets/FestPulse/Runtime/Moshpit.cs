using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The scripted moshpit. At rest the moshers dance spread over the patch the spawner left for
    /// them. Key M makes them clear it, opening a round gap, and run along its edge; M again and they
    /// fill the patch back up. It can be repeated as often as wanted.
    /// </summary>
    public class Moshpit : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        [Tooltip("Running speed around the ring, m/s.")]
        public float Speed = 1.8f;
        public Key Trigger = Key.M;

        public bool Running { get; private set; }

        [Tooltip("Seconds the gap takes to open or close.")]
        public float OpenSeconds = 2.5f;

        float _turned;  // radians run so far
        float _open;    // 0: the patch is full, 1: everyone on the edge
        bool _placed;

        void Update()
        {
            if (Keyboard.current != null && Keyboard.current[Trigger].wasPressedThisFrame) Toggle();
            if (Crowd.Moshers.Count == 0) return;
            float open = Mathf.MoveTowards(_open, Running ? 1f : 0f, Time.deltaTime / OpenSeconds);
            if (_placed && !Running && open == _open) return;
            _open = open;
            _placed = true;
            if (Running) _turned += Speed / Crowd.PitRadius * Time.deltaTime;
            Place(Running);
        }

        public void Toggle()
        {
            if (Crowd.Moshers.Count == 0) { Debug.LogError("[Moshpit] the crowd has no moshers"); return; }
            Running = !Running;
            foreach (var mosher in Crowd.Moshers) mosher.Mosh(Running, Speed);
            Debug.Log($"[Moshpit] {(Running ? "starts" : "stops")} at t={Time.time:F1}");
        }

        static float Frac(float x) => x - Mathf.Floor(x);

        /// <summary>Puts every mosher between their spot in the full patch and their place on the edge:
        /// facing along the edge while running, the centre otherwise.</summary>
        void Place(bool running)
        {
            var centre = Crowd.PitCentreWorld;
            int count = Crowd.Moshers.Count;
            for (int i = 0; i < count; i++)
            {
                // Everyone goes the same way round, but at their own pace, so they overtake and bump;
                // each also swings in and out, and now and then charges through the middle.
                float pace = 0.65f + 0.7f * Frac(i * 0.618f);
                float angle = _turned * pace + 2f * Mathf.PI * i / count
                              + 1.2f * (Mathf.PerlinNoise(i * 7.3f, _turned * 0.6f) - 0.5f);
                float swing = Mathf.PerlinNoise(i * 3.1f + 20f, _turned * 0.9f);
                float charge = Mathf.Pow(Mathf.Max(0f, Mathf.Sin(_turned * 0.8f + i * 2.39996f)), 6f);
                float radius = Crowd.PitRadius * Mathf.Clamp(0.45f + 1.1f * swing - 0.8f * charge, 0.15f, 1.15f);
                var out_ = new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle));
                // At rest a sunflower spread fills the disc, so no gap shows before the pit starts.
                float rest = i * 2.39996f;
                var spot = new Vector3(Mathf.Cos(rest), 0f, Mathf.Sin(rest)) * (Crowd.PitRadius * Mathf.Sqrt((i + 0.5f) / count));
                var at = centre + Vector3.Lerp(spot, out_ * radius, Mathf.SmoothStep(0f, 1f, _open));
                var mosher = Crowd.Moshers[i].transform;
                var step = at - mosher.position;
                var facing = running && step.sqrMagnitude > 1e-6f ? step : -out_;
                mosher.SetPositionAndRotation(at, Quaternion.LookRotation(new Vector3(facing.x, 0f, facing.z)));
            }
        }
    }
}
