using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The scripted fight: key B sends the patrol drone to hover over the fighters and they start
    /// lunging and punching at each other; B again and they calm down, the drone stays a few more
    /// seconds (so its last frames show a calm crowd) and goes back on patrol.
    /// </summary>
    public class Fight : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        public DronePatrol Drone;
        [Tooltip("Where the drone hovers to watch, world space.")]
        public Vector3 Station;
        public float LungeM = 0.6f, LungeHz = 0.9f;
        public float StayAfterS = 8f;
        public Key Trigger = Key.B;

        public bool Running { get; private set; }

        float _startedAt, _stoppedAt = -1f;

        void Update()
        {
            if (Keyboard.current != null && Keyboard.current[Trigger].wasPressedThisFrame) Toggle();
            if (!Running && _stoppedAt >= 0f && Time.time - _stoppedAt >= StayAfterS)
            {
                _stoppedAt = -1f;
                Drone.Station = null;
            }
            if (Running) Place(Time.time - _startedAt);
        }

        public void Toggle()
        {
            if (Crowd.Fighters.Count == 0) { Debug.LogError("[Fight] the crowd has no fighters"); return; }
            Running = !Running;
            foreach (var fighter in Crowd.Fighters) fighter.SetFighting(Running);
            if (Running)
            {
                _startedAt = Time.time;
                _stoppedAt = -1f;
                Drone.Station = Station;
            }
            else
            {
                _stoppedAt = Time.time;
                Place(0f);
            }
            Debug.Log($"[Fight] {(Running ? "starts" : "stops")} at t={Time.time:F1}");
        }

        /// <summary>Every fighter on a small ring facing the middle, lunging in and out, each out of step.</summary>
        void Place(float seconds)
        {
            var centre = Crowd.FightCentreWorld;
            int count = Crowd.Fighters.Count;
            for (int i = 0; i < count; i++)
            {
                float angle = 2f * Mathf.PI * i / count;
                var out_ = new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle));
                float lunge = LungeM * Mathf.Sin(2f * Mathf.PI * (LungeHz * seconds + (float)i / count));
                Crowd.Fighters[i].transform.SetPositionAndRotation(centre + out_ * (Crowd.FightRadius + lunge),
                                                                   Quaternion.LookRotation(-out_));
            }
        }
    }
}
