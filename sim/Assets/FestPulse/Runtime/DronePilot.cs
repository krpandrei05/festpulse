using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// Lets the presenter fly drone-t1, the drone that watches the crowd: arrows move it, R and V
    /// climb and descend, Z and X turn it, 9 puts it over the moshpit, 0 sends it back to where it started. Its camera moves with
    /// it and every label line carries the camera's pose, so the pipeline keeps placing people on the
    /// map. Adds itself on Play, so the scene does not have to be built again.
    /// </summary>
    public class DronePilot : MonoBehaviour
    {
        public Transform Body, Eye;
        public float Speed = 6f, ClimbSpeed = 3f, TurnDegPerS = 40f;
        public float MinHeight = 10f, MaxHeight = 25f, MaxFromHomeM = 75f;

        Vector3 _home, _bodyOffset;
        Quaternion _homeEye, _homeBody;
        float _lastRealTime;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Attach()
        {
            var body = GameObject.Find("drone-t1");
            var eye = GameObject.Find("drone-t1-rgb");
            if (body == null || eye == null) return;  // not the festival site
            var pilot = body.AddComponent<DronePilot>();
            pilot.Body = body.transform;
            pilot.Eye = eye.transform;
        }

        void Start()
        {
            _home = Eye.position;
            _homeEye = Eye.rotation;
            _homeBody = Body.rotation;
            _bodyOffset = Body.position - Eye.position;
            _lastRealTime = Time.realtimeSinceStartup;
        }

        void Update()
        {
            // Real time: the recorder fixes the game's time step, which would tie flying to the frame rate.
            float dt = Mathf.Min(Time.realtimeSinceStartup - _lastRealTime, 0.1f);
            _lastRealTime = Time.realtimeSinceStartup;

            var keys = Keyboard.current;
            if (keys == null) return;
            if (keys.digit0Key.wasPressedThisFrame) Home();
            else if (keys.digit9Key.wasPressedThisFrame) OverPit();
            else
            {
                var move = new Vector3(Axis(keys.rightArrowKey.isPressed, keys.leftArrowKey.isPressed),
                                       Axis(keys.rKey.isPressed, keys.vKey.isPressed),
                                       Axis(keys.upArrowKey.isPressed, keys.downArrowKey.isPressed));
                Fly(move, Axis(keys.xKey.isPressed, keys.zKey.isPressed), dt);
            }
        }

        /// <summary>Back to the home heading, moved so the moshpit is in the middle of the picture.</summary>
        public void OverPit()
        {
            var pit = FindFirstObjectByType<Moshpit>();
            if (pit == null) return;
            Home();
            var forward = Vector3.ProjectOnPlane(Eye.forward, Vector3.up).normalized;
            var aimed = Eye.position + Eye.forward * (Eye.position.y / Mathf.Max(0.1f, -Eye.forward.y));
            var shift = pit.Crowd.PitCentreWorld - new Vector3(aimed.x, 0f, aimed.z);
            Eye.position += new Vector3(shift.x, 0f, shift.z);
            Body.position = Eye.position + _bodyOffset;
        }

        static float Axis(bool plus, bool minus) => (plus ? 1f : 0f) - (minus ? 1f : 0f);

        /// <summary>One step: move in the drone's own heading (x right, y up, z forward) and turn.</summary>
        public void Fly(Vector3 move, float turn, float dt)
        {
            if (move == Vector3.zero && turn == 0f) return;
            var spin = Quaternion.Euler(0f, turn * TurnDegPerS * dt, 0f);
            Eye.rotation = spin * Eye.rotation;
            Body.rotation = spin * Body.rotation;
            _bodyOffset = spin * _bodyOffset;

            var heading = Quaternion.Euler(0f, Eye.eulerAngles.y, 0f);
            var at = Eye.position + heading * new Vector3(move.x * Speed, 0f, move.z * Speed) * dt;
            var away = Vector3.ClampMagnitude(new Vector3(at.x - _home.x, 0f, at.z - _home.z), MaxFromHomeM);
            float height = Mathf.Clamp(Eye.position.y + move.y * ClimbSpeed * dt, MinHeight, MaxHeight);
            Eye.position = new Vector3(_home.x + away.x, height, _home.z + away.z);
            Body.position = Eye.position + _bodyOffset;
        }

        public void Home()
        {
            _bodyOffset = Quaternion.Inverse(Eye.rotation * Quaternion.Inverse(_homeEye)) * _bodyOffset;
            Eye.SetPositionAndRotation(_home, _homeEye);
            Body.SetPositionAndRotation(_home + _bodyOffset, _homeBody);
        }
    }
}
