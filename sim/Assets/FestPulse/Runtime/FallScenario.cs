using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The scripted fallen-person incident (ticket A5): press F with the Game view focused and the
    /// crowd's faller falls backwards, across the view of the front-of-house camera, and stays down.
    /// Same person, same spot, same clip every time.
    /// </summary>
    public class FallScenario : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        public Key Trigger = Key.F;

        void Update()
        {
            if (Keyboard.current != null && Keyboard.current[Trigger].wasPressedThisFrame) Fall();
        }

        public void Fall()
        {
            if (Crowd.Faller == null) { Debug.LogError("[FallScenario] the crowd has no faller"); return; }
            Crowd.Faller.Fall();
            Debug.Log($"[FallScenario] person {Crowd.Faller.Pid} falls at t={Time.time:F1}");
        }
    }
}
