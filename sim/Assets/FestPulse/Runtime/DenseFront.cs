using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// The live scene's dense zone: a baked crowd from the moshpit to the main stage, while the
    /// spawner's sparse crowd stays behind it, where the fall and the fight happen. Starting the pit
    /// opens a round gap in the dense crowd. Adds itself on Play, so the scene does not have to be
    /// built again; delete this file to get the sparse scene back.
    /// </summary>
    public class DenseFront : MonoBehaviour
    {
        public float DensityScale = 1f;
        public float OpenSeconds = 2.5f;

        BakedCrowd _baked;
        CrowdSpawner _crowd;
        Moshpit _pit;
        float _open;  // 0: full, 1: the gap is open
        static Vector3 _anchor;  // where the scene's pit was built; the zones are laid out from it

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Attach()
        {
            if (GameObject.Find("drone-t1") == null) return;  // not the festival site
            new GameObject("DenseFront").AddComponent<DenseFront>();
            PostDrones();
        }

        /// <summary>
        /// Two drones over each zone, left and right: t3 and t4 watch the dense crowd (looking at the
        /// stage), t1 (flown by the presenter) and t2 the sparse one. t2 to t4 hold still, as only a
        /// drone holding still sends images. Runs before the recorder starts, so it records all four.
        /// </summary>
        static void PostDrones()
        {
            var crowd = FindFirstObjectByType<CrowdSpawner>();
            var recorder = FindFirstObjectByType<EpisodeRecorder>();
            var template = recorder.Cameras.Find(c => c.SensorId == "drone-t2-rgb").Camera;
            var toStage = crowd.transform.forward;
            var right = crowd.transform.right;
            var pit = crowd.PitCentreWorld;
            _anchor = pit;
            float side = Mathf.Sign(Vector3.Dot(GameObject.Find("drone-t1").transform.position - pit, right));

            Post("drone-t2", pit - toStage * 2f - right * (side * 14f), -toStage);
            recorder.Cameras.Find(c => c.SensorId == "drone-t2-rgb").Kind = "tethered";
            foreach (var (name, offset) in new[] { ("drone-t3", -13f), ("drone-t4", 30f) })
            {
                var drone = Post(name, pit - toStage * 6f + right * offset, toStage);
                var camera = Instantiate(template.gameObject, drone.transform, false).GetComponent<Camera>();
                camera.name = name + "-rgb";
                recorder.Cameras.Add(new CaptureCamera { SensorId = camera.name, Camera = camera,
                    // The server looks for pits only on cameras of kind "drone" (--motion-kinds drone):
                    // only drone-t4 has the pit, and hole-events on all four cameras falls behind.
                    Kind = name == "drone-t4" ? "drone" : "tethered" });
            }

            // The pit goes to the middle of the left-hand crowd, in the middle of drone-t4's picture.
            var centre = GameObject.Find("drone-t4").transform.position + toStage * 17f;
            var local = crowd.transform.InverseTransformPoint(new Vector3(centre.x, 0f, centre.z));
            crowd.PitCentre = new Vector2(local.x, local.z);
        }

        static DronePatrol Post(string name, Vector3 ground, Vector3 facing)
        {
            var drone = GameObject.Find(name).GetComponent<DronePatrol>();
            var at = new Vector3(ground.x, 16f, ground.z);
            drone.transform.SetPositionAndRotation(at, Quaternion.LookRotation(facing));
            drone.Station = at;
            return drone;
        }

        System.Collections.IEnumerator Start()
        {
            yield return null;  // the spawner and the scripted people exist after the first frame
            _crowd = FindFirstObjectByType<CrowdSpawner>();
            _pit = FindFirstObjectByType<Moshpit>();
            var presenter = FindFirstObjectByType<PresenterCamera>();

            _baked = gameObject.AddComponent<BakedCrowd>();
            _baked.Avatars = _crowd.Avatars;
            _baked.MaleController = _crowd.MaleController;
            _baked.FemaleController = _crowd.FemaleController;
            foreach (var name in new[] { "drone-t1-rgb", "drone-t2-rgb", "drone-t3-rgb", "drone-t4-rgb" })
                foreach (var camera in Resources.FindObjectsOfTypeAll<Camera>())
                    if (camera.name == name && camera.gameObject.scene.IsValid()) _baked.ViewCameras.Add(camera);
            if (presenter != null) { _baked.ViewCameras.Add(presenter.Normal); _baked.ViewCameras.Add(presenter.Infrared); }
            _baked.Bake();

            var toStage = _crowd.transform.forward;
            var pit = _crowd.PitCentreWorld;
            float back = _crowd.PitRadius + 7f;  // hole-events wants crowd well beyond the gap, on all sides
            var fall = _crowd.transform.TransformPoint(new Vector3(_crowd.ClearCentre.x, 0f, _crowd.ClearCentre.y));
            _baked.Place(1, DensityScale, p =>
                Vector3.Dot(new Vector3(p.x, 0f, p.y) - _anchor, toStage) < -back
                || (new Vector2(fall.x, fall.z) - p).sqrMagnitude < 5f * 5f
                // Thinner away from the pit: the crowd packed around the gap must stand out (hole-events).
                || Vector2.Distance(p, new Vector2(pit.x, pit.z)) > _crowd.PitRadius + 3f
                    && Mathf.Repeat(Mathf.Sin(p.x * 12.9898f + p.y * 78.233f) * 43758.5453f, 1f) < 0.4f);
            // The moshers stay among the crowd until the pit opens: cleared spots would read as a hole.
            foreach (var person in _crowd.People)
                if (!_crowd.Moshers.Contains(person)) _baked.Clear(person.transform.position, 0.5f);
        }

        void Update()
        {
            if (_baked == null || _pit == null || !_baked.Baked) return;
            float open = Mathf.MoveTowards(_open, _pit.Running ? 1f : 0f, Time.deltaTime / OpenSeconds);
            if (open == _open) return;
            float radius = open * (_crowd.PitRadius + 0.6f);
            if (open > _open) _baked.Hide(_crowd.PitCentreWorld, radius);
            else _baked.ShowHidden(_crowd.PitCentreWorld, radius);
            _open = open;
        }
    }
}
