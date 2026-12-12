using UnityEngine;
using UnityEngine.InputSystem;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The Game view's camera for showing the demo: number keys jump to a view (the overview, the
    /// drones and what they see, each scenario, the ambulance), WASD with Q/E and the right mouse
    /// button fly anywhere, H hides the caption. It only draws to the screen: the cameras the
    /// pipeline reads are not touched.
    /// </summary>
    public class PresenterCamera : MonoBehaviour
    {
        public Camera Normal, Infrared;          // one of them draws the Game view
        public Camera FixedDroneEye, PatrolEye;  // the capture cameras of drone-t1 and drone-t2
        public Transform PatrolDrone;
        public CrowdSpawner Crowd;
        public Ambulance Ambulance;
        public float FlySpeed = 15f, LookDegPerPixel = 0.15f;

        static readonly string[] Names =
        {
            "Overview", "Patrol drone", "Drone view (watching)", "Drone view (patrol)",
            "Moshpit", "Fallen person", "Fight", "Ambulance",
        };

        int _view;  // index into Names, or -1 while flying freely
        Vector3 _homePosition;
        Quaternion _homeRotation;
        float _fov, _lastRealTime;
        bool _caption = true;

        void Start()
        {
            _homePosition = transform.position;
            _homeRotation = transform.rotation;
            _fov = Normal.fieldOfView;
            _lastRealTime = Time.realtimeSinceStartup;
            Show(0);
        }

        /// <summary>Jumps to a view, 0..7 in the order of the number keys.</summary>
        public void Show(int view)
        {
            _view = view;
            Place();
        }

        void LateUpdate()
        {
            // Real time: the recorder fixes the game's time step, which would tie flying to the frame rate.
            float dt = Mathf.Min(Time.realtimeSinceStartup - _lastRealTime, 0.1f);
            _lastRealTime = Time.realtimeSinceStartup;

            var keys = Keyboard.current;
            if (keys != null)
            {
                for (int i = 0; i < Names.Length; i++)
                    if (keys[Key.Digit1 + i].wasPressedThisFrame || keys[Key.Numpad1 + i].wasPressedThisFrame) Show(i);
                if (keys.hKey.wasPressedThisFrame) _caption = !_caption;
                Fly(keys, dt);
            }
            if (_view >= 0) Place();
        }

        void Fly(Keyboard keys, float dt)
        {
            var mouse = Mouse.current;
            bool looking = mouse != null && mouse.rightButton.isPressed;
            var move = new Vector3(Axis(keys.dKey, keys.aKey), Axis(keys.eKey, keys.qKey), Axis(keys.wKey, keys.sKey));
            if (!looking && move == Vector3.zero) return;

            if (_view >= 0)
            {
                _view = -1;  // carry on from where the view was, on the normal camera
                Use(Normal, _fov);
            }
            if (looking)
            {
                var delta = mouse.delta.ReadValue() * LookDegPerPixel;
                var angles = transform.eulerAngles;
                float pitch = angles.x > 180f ? angles.x - 360f : angles.x;
                transform.rotation = Quaternion.Euler(Mathf.Clamp(pitch - delta.y, -89f, 89f), angles.y + delta.x, 0f);
            }
            float speed = FlySpeed * (keys.shiftKey.isPressed ? 3f : 1f);
            var step = transform.right * move.x + Vector3.up * move.y + transform.forward * move.z;
            var position = transform.position + step * (speed * dt);
            position.y = Mathf.Max(position.y, 0.5f);
            transform.position = position;
            Match(Infrared);
        }

        static float Axis(UnityEngine.InputSystem.Controls.KeyControl plus, UnityEngine.InputSystem.Controls.KeyControl minus) =>
            (plus.isPressed ? 1f : 0f) - (minus.isPressed ? 1f : 0f);

        void Place()
        {
            var up = Vector3.up;
            var toStage = Crowd.transform.forward;
            switch (_view)
            {
                case 0: Use(Normal, _fov); Pose(_homePosition, _homeRotation); break;
                case 1:
                    Use(Normal, _fov);
                    var drone = PatrolDrone.position;
                    Aim(drone - PatrolDrone.forward * 10f + up * 4f, drone + PatrolDrone.forward * 5f - up * 1.5f);
                    break;
                case 2: See(FixedDroneEye); break;
                case 3: See(PatrolEye); break;
                case 4: Use(Normal, _fov); Aim(Crowd.PitCentreWorld - toStage * 6f + up * 12f, Crowd.PitCentreWorld); break;
                case 5:
                    Use(Normal, _fov);
                    var body = Crowd.transform.TransformPoint(new Vector3(Crowd.ClearCentre.x, 0f, Crowd.ClearCentre.y));
                    var viewer = Crowd.transform.TransformDirection(new Vector3(Crowd.ClearToViewer.x, 0f, Crowd.ClearToViewer.y));
                    Aim(body + viewer * 6f + up * 4.5f, body + up * 0.3f);
                    break;
                case 6: Use(Normal, _fov); Aim(Crowd.FightCentreWorld - toStage * 8f + up * 5f, Crowd.FightCentreWorld + up); break;
                case 7:
                    Use(Normal, _fov);
                    var ambulance = Ambulance.transform;
                    Aim(ambulance.position - ambulance.forward * 13f + up * 6f, ambulance.position + up * 1.5f);
                    break;
            }
        }

        /// <summary>Shows what a drone's camera sees, with its infrared look.</summary>
        void See(Camera eye)
        {
            Use(Infrared, eye.fieldOfView);
            Pose(eye.transform.position, eye.transform.rotation);
        }

        void Use(Camera camera, float fov)
        {
            Normal.enabled = camera == Normal;
            Infrared.enabled = camera == Infrared;
            camera.fieldOfView = fov;
        }

        void Aim(Vector3 from, Vector3 at) => Pose(from, Quaternion.LookRotation(at - from, Vector3.up));

        void Pose(Vector3 position, Quaternion rotation)
        {
            transform.SetPositionAndRotation(position, rotation);
            Match(Infrared);
        }

        void Match(Camera other) => other.transform.SetPositionAndRotation(transform.position, transform.rotation);

        void OnGUI()
        {
            if (!_caption) return;
            var title = new GUIStyle(GUI.skin.box) { fontSize = 24, alignment = TextAnchor.MiddleLeft, padding = new RectOffset(12, 12, 6, 6) };
            var help = new GUIStyle(GUI.skin.box) { fontSize = 14, alignment = TextAnchor.MiddleLeft, padding = new RectOffset(12, 12, 4, 4) };
            GUILayout.BeginArea(new Rect(12, 12, 760, 120));
            GUILayout.BeginVertical();
            GUILayout.BeginHorizontal();
            GUILayout.Box(_view < 0 ? "Free flight" : Names[_view], title);
            GUILayout.FlexibleSpace();
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            GUILayout.Box("1-8 views  |  WASD, Q/E, right mouse: fly  |  M pit  F fall  B fight  G ambulance  |  H hide", help);
            GUILayout.FlexibleSpace();
            GUILayout.EndHorizontal();
            GUILayout.EndVertical();
            GUILayout.EndArea();
        }
    }
}
