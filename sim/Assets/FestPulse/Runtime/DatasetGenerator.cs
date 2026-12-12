using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using FestPulse.Sim.Data;
using UnityEngine;
using UnityEngine.Experimental.Rendering;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// Data mode (docs/architecture.md section 11): writes a dataset of randomized episodes of the
    /// main stage crowd, for S's training. Each episode places the baked crowd again (seed and
    /// density vary), poses cameras around a random spot and records either a still (one frame,
    /// many cameras, some people already lying) or a clip (labels at Fps, an image every
    /// ImageEvery frames, sometimes one person falls). With Views set, clips are filmed from the
    /// final drone positions instead: the counting drone above the episode's spot and a patrol drone
    /// at a stop that sees it, each at its own resolution and image rate.
    /// Started by FestPulse > Generate Dataset.
    /// </summary>
    public class DatasetGenerator : MonoBehaviour
    {
        public BakedCrowd Crowd;
        public GameObject[] Avatars;
        public RuntimeAnimatorController MaleController, FemaleController;
        [Tooltip("A drone sensor camera to clone (keeps its infrared volume mask).")]
        public Camera DroneTemplate;
        [Tooltip("The fixed cameras of the main stage, used where they are mounted.")]
        public Camera[] FixedCameras;
        [Tooltip("Final drone positions (DroneViews); empty: random drones and the fixed cameras.")]
        public List<DroneView> Views = new List<DroneView>();
        [Tooltip("Images per second of a patrol drone in the dataset; 0: the sensor's own. At 80 m a frame "
               + "holds thousands of labelled people, so the sensor's 5 fps made clips of 0.5 GB.")]
        public float PatrolImageFps = 1f;
        public string OutDir;
        public string Dataset = "fp-synth-v1";
        public string SimGitSha = "";
        public int Clips = 60, Stills = 150;
        [Range(0f, 1f)] public float FallShare = 0.65f;
        public float ClipSeconds = 20f, Fps = 10f;
        public int ImageEvery = 10;
        public int StillDrones = 4;
        [Tooltip("Share of episodes held out with every drone at 110-125 m (test split).")]
        [Range(0f, 1f)] public float HighDroneShare = 0.12f;
        public int Seed = 1000;
        public int Width = 1280, Height = 720, JpegQuality = 90;
        [Tooltip("Fixed cameras label nobody farther than this (people there are a few pixels tall).")]
        public float FixedLabelRangeM = 60f;
        [Tooltip("Clip frames without an image label only the people within this distance of the episode's spot.")]
        public float FocusLabelRadiusM = 8f;

        public bool Done { get; private set; }
        public string Status { get; private set; } = "";
        public Action Finished;

        readonly List<string> _ids = new List<string>();
        readonly HashSet<string> _highDrone = new HashSet<string>();

        sealed class Capture
        {
            public string SensorId, Kind;
            public Camera Camera;
            public RenderTexture Target;
            public bool Clone;
            public int Width, Height;
            public float Fps;  // images per second; 0: the episode's image_every
            public float LabelRangeM = float.MaxValue;
        }

        IEnumerator Start()
        {
            Application.runInBackground = true;
            if (!Crowd.Baked) Crowd.Bake();
            var kinds = new List<bool>();  // true: clip
            for (int i = 0; i < Clips; i++) kinds.Add(true);
            for (int i = 0; i < Stills; i++) kinds.Add(false);
            var order = new System.Random(Seed);
            kinds = kinds.OrderBy(_ => order.Next()).ToList();  // mixed, so a partial run is still useful

            var started = Time.realtimeSinceStartup;
            for (int e = 0; e < kinds.Count; e++)
            {
                string id = $"ep-{e + 1:D4}";
                yield return kinds[e] ? Clip(id, Seed + e) : Still(id, Seed + e);
                _ids.Add(id);
                WriteManifest();
                float per = (Time.realtimeSinceStartup - started) / (e + 1);
                Status = $"{e + 1}/{kinds.Count} episodes, {per:F0} s each, about {per * (kinds.Count - e - 1) / 60f:F0} min left";
                Debug.Log($"[DatasetGenerator] {id} ({(kinds[e] ? "clip" : "still")}) done; {Status}");
            }
            Time.captureDeltaTime = 0f;
            Done = true;
            Finished?.Invoke();
        }

        // ---------------------------------------------------------------- episodes

        IEnumerator Still(string id, int seed)
        {
            var rng = new System.Random(seed);
            float density = Lerp(rng, 0.55f, 1f);
            Crowd.Place(seed, density);
            var focus = Crowd.RandomPerson(rng);
            var agents = new List<PersonAgent>();
            var events = new List<Dictionary<string, object>>();
            int fallers = rng.Next(1, 4);
            for (int k = 0; k < fallers; k++)
            {
                var spot = Crowd.RandomPersonNear(rng, focus, 14f);
                if (spot == null) continue;
                var agent = Faller(rng, spot.Value, agents.Count + 1);
                agents.Add(agent);
            }
            var cams = new List<Capture>();
            bool high = rng.NextDouble() < HighDroneShare;
            for (int k = 0; k < StillDrones; k++) cams.Add(Drone(rng, focus, $"d{k}", id, high));
            foreach (var f in FixedCameras) cams.Add(Fixed(f));

            Time.captureDeltaTime = 1f / Fps;
            yield return null;  // agents start their clips
            foreach (var a in agents) a.Fall();
            for (int i = 0; i < Mathf.CeilToInt((PersonAgent.LandedAfterS + 1f) * Fps); i++) yield return null;
            foreach (var a in agents)
                events.Add(new Dictionary<string, object>
                {
                    ["type"] = "fallen_person", ["t_start"] = 0.0, ["center"] = SiteFrame.Ground(a.Pelvis),
                    ["person_ids"] = new[] { a.Pid },
                });

            yield return Record(id, seed, "still", cams, agents, frames: 1, imageEvery: 1, density, focus, events, null);
            Cleanup(cams, agents);
        }

        IEnumerator Clip(string id, int seed)
        {
            var rng = new System.Random(seed);
            float density = Lerp(rng, 0.55f, 1f);
            Crowd.Place(seed, density);
            var focus = Crowd.RandomPerson(rng);
            var agents = new List<PersonAgent>();
            bool fall = rng.NextDouble() < FallShare;
            PersonAgent faller = null;
            float fallAt = Lerp(rng, 3f, ClipSeconds - 8f);
            if (fall)
            {
                var spot = Crowd.RandomPersonNear(rng, focus, 6f);
                if (spot != null) { faller = Faller(rng, spot.Value, 1); agents.Add(faller); }
            }
            bool high = rng.NextDouble() < HighDroneShare;
            List<Capture> cams;
            if (Views.Count > 0)
            {
                var (counting, patrol) = DroneViews.For(Views, faller != null ? faller.transform.position : focus);
                cams = new List<Capture> { At(counting), At(patrol) };
            }
            else cams = new List<Capture> { Drone(rng, focus, "d0", id, high), Fixed(FixedCameras[rng.Next(FixedCameras.Length)]) };

            Time.captureDeltaTime = 1f / Fps;
            for (int i = 0; i < Mathf.CeilToInt(Fps); i++) yield return null;  // 1 s warm-up
            var events = new List<Dictionary<string, object>>();
            yield return Record(id, seed, "clip", cams, agents, Mathf.RoundToInt(ClipSeconds * Fps), ImageEvery, density, focus, events,
                                frame =>
                                {
                                    if (faller == null || faller.FellAt >= 0f || frame / Fps < fallAt) return;
                                    faller.Fall();
                                    events.Add(new Dictionary<string, object>
                                    {
                                        ["type"] = "fallen_person", ["t_start"] = Math.Round(frame / (double)Fps, 1),
                                        ["center"] = SiteFrame.Ground(faller.transform.position), ["person_ids"] = new[] { faller.Pid },
                                    });
                                });
            Cleanup(cams, agents);
        }

        /// <summary>A PersonAgent dancing where a baked person stood, with room cleared for its fall.</summary>
        PersonAgent Faller(System.Random rng, Vector3 at, int pid)
        {
            float yaw = Lerp(rng, 0f, 360f);
            var rotation = Quaternion.Euler(0f, yaw, 0f);
            // The fall clip lands the body about 0.9 m behind where the person stood.
            Crowd.Clear(at - rotation * Vector3.forward * 0.9f, 1.4f);
            Crowd.Clear(at, 0.6f);
            var model = Avatars[rng.Next(Avatars.Length)];
            var go = Instantiate(model, at, rotation);
            go.name = $"faller_{pid}_{model.name}";
            go.GetComponent<Animator>().runtimeAnimatorController = model.name.StartsWith("Female") ? FemaleController : MaleController;
            var agent = go.AddComponent<PersonAgent>();
            agent.Pid = pid;
            agent.Activity = PersonActivity.Dancing;
            agent.Seed = rng.Next();
            agent.Precise = true;
            return agent;
        }

        /// <param name="high">A held-out episode: every drone flies 110-125 m (test split only).</param>
        Capture Drone(System.Random rng, Vector3 focus, string sensorId, string episodeId, bool high)
        {
            double pick = rng.NextDouble();
            float height = high ? Lerp(rng, 110f, 125f) : pick < 0.7 ? Lerp(rng, 46f, 56f) : Lerp(rng, 65f, 75f);
            float pitch = Lerp(rng, 60f, 90f), yaw = Lerp(rng, 0f, 360f);
            var rotation = Quaternion.Euler(pitch, yaw, 0f);
            var forward = rotation * Vector3.forward;
            var target = focus + new Vector3(Lerp(rng, -6f, 6f), 0f, Lerp(rng, -6f, 6f));
            var position = target - forward * (height / Mathf.Max(0.2f, -forward.y));
            var go = Instantiate(DroneTemplate.gameObject);
            go.name = $"{episodeId}-{sensorId}";
            var cam = go.GetComponent<Camera>();
            cam.transform.SetParent(null);
            cam.transform.SetPositionAndRotation(position, rotation);
            cam.fieldOfView = height > 100f ? 35f : 25f;
            if (height > 90f) _highDrone.Add(episodeId);
            return Prepare(new Capture { SensorId = sensorId, Kind = "drone", Camera = cam, Clone = true });
        }

        Capture At(DroneView view)
        {
            var go = Instantiate(DroneTemplate.gameObject);
            go.name = view.SensorId;
            var cam = go.GetComponent<Camera>();
            cam.transform.SetParent(null);
            cam.transform.SetPositionAndRotation(view.Position, view.Rotation);
            cam.fieldOfView = view.VfovDeg;
            return Prepare(new Capture
            {
                SensorId = view.SensorId, Kind = view.Kind, Camera = cam, Clone = true,
                Width = view.Width, Height = view.Height,
                Fps = view.Kind == "drone" && PatrolImageFps > 0f ? PatrolImageFps : view.Fps,
            });
        }

        Capture Fixed(Camera camera) =>
            Prepare(new Capture { SensorId = camera.name, Kind = "fixed", Camera = camera, LabelRangeM = FixedLabelRangeM });

        Capture Prepare(Capture c)
        {
            if (c.Width == 0) { c.Width = Width; c.Height = Height; }
            c.Target = new RenderTexture(c.Width, c.Height, 24, GraphicsFormat.R8G8B8A8_SRGB);
            c.Camera.targetTexture = c.Target;
            c.Camera.enabled = false;
            return c;
        }

        void Cleanup(List<Capture> cams, List<PersonAgent> agents)
        {
            foreach (var c in cams)
            {
                c.Camera.enabled = false;
                c.Camera.targetTexture = null;
                c.Target.Release();
                if (c.Clone) Destroy(c.Camera.gameObject);
            }
            foreach (var a in agents) Destroy(a.gameObject);
        }

        // ---------------------------------------------------------------- recording

        IEnumerator Record(string id, int seed, string kind, List<Capture> cams, List<PersonAgent> agents, int frames, int imageEvery,
                           float density, Vector3 focus, List<Dictionary<string, object>> events, Action<int> beforeFrame)
        {
            Crowd.ViewCameras = cams.Select(c => c.Camera).ToList();
            var episode = new EpisodeInfo
            {
                EpisodeId = id, Kind = kind, Seed = seed,
                Zone = BakedCrowd.InGolden(focus) ? "main-golden" : "main-front",
                DurationS = frames / Fps, Fps = Fps, ImageEvery = imageEvery,
                Conditions = new ConditionsInfo { TimeOfDay = "night", StageLights = true, DensityTarget = (float)Math.Round(density, 2) },
                Cameras = cams.Select(c => Info(c, imageEvery)).ToList(),
                Events = events,
                Stage = new StageInfo { StageId = "main" },
            };
            var writer = new EpisodeWriter(OutDir, Manifest(), episode);
            var readbacks = cams.ToDictionary(c => c, c => new Texture2D(c.Width, c.Height, TextureFormat.RGB24, false));
            int Every(Capture c) => ImageSchedule.Every(Fps, c.Fps, imageEvery);
            var occlusion = new CrowdOcclusion(new SceneOcclusion(agents), Crowd);
            var snapshots = new List<PersonSnapshot>();
            try
            {
                for (int frame = 0; frame < frames; frame++)
                {
                    beforeFrame?.Invoke(frame);
                    foreach (var c in cams) c.Camera.enabled = frame % Every(c) == 0;
                    yield return new WaitForEndOfFrame();
                    snapshots.Clear();
                    foreach (var a in agents) snapshots.Add(a.Snapshot(precise: true));
                    foreach (var c in cams)
                    {
                        bool image = frame % Every(c) == 0;
                        var spec = Spec(c);
                        var people = new List<PersonSnapshot>(snapshots);
                        float keepR2 = (FocusLabelRadiusM + 2f) * (FocusLabelRadiusM + 2f);
                        Crowd.Snapshots(people, new[] { spec }, keep: image ? null
                            : (Func<Vector3, bool>)(p => new Vector2(p.x - focus.x, p.z - focus.z).sqrMagnitude < keepR2));
                        if (c.LabelRangeM < float.MaxValue)
                        {
                            float r2 = c.LabelRangeM * c.LabelRangeM;
                            people.RemoveAll(p => (p.Pelvis - spec.Position).sqrMagnitude > r2);
                        }
                        if (!image)
                        {
                            // Frames without an image feed temporal models only: label the people
                            // around the episode's spot, not the whole crowd in view.
                            float r2 = FocusLabelRadiusM * FocusLabelRadiusM;
                            people.RemoveAll(p => new Vector2(p.Pelvis.x - focus.x, p.Pelvis.z - focus.z).sqrMagnitude > r2);
                        }
                        var label = FrameLabeler.Label(spec, people, occlusion);
                        byte[] jpeg = null;
                        if (image)
                        {
                            var previous = RenderTexture.active;
                            RenderTexture.active = c.Target;
                            var readback = readbacks[c];
                            readback.ReadPixels(new Rect(0, 0, c.Width, c.Height), 0, 0);
                            readback.Apply(false);
                            RenderTexture.active = previous;
                            jpeg = readback.EncodeToJPG(JpegQuality);
                        }
                        writer.WriteFrame(c.SensorId, frame, frame / Fps, label, jpeg);
                    }
                    writer.UpdateEpisode(episode);  // events may have been added this frame
                    yield return null;  // advance exactly 1 / Fps
                }
            }
            finally
            {
                foreach (var c in cams) c.Camera.enabled = false;
                foreach (var readback in readbacks.Values) Destroy(readback);
                writer.Dispose();
            }
        }

        static CameraSpec Spec(Capture c)
        {
            var cam = c.Camera;
            float fy = c.Height * 0.5f / Mathf.Tan(cam.fieldOfView * 0.5f * Mathf.Deg2Rad);
            return new CameraSpec(cam.transform.position, cam.transform.rotation, c.Width, c.Height, fy, fy, c.Width * 0.5f, c.Height * 0.5f);
        }

        CameraInfo Info(Capture c, int imageEvery)
        {
            var spec = Spec(c);
            var site = SiteFrame.ToSite(c.Camera.transform.position);
            return new CameraInfo
            {
                SensorId = c.SensorId, Kind = c.Kind, Modality = "rgb", Width = c.Width, Height = c.Height,
                ImageEvery = ImageSchedule.Override(ImageSchedule.Every(Fps, c.Fps, imageEvery), imageEvery),
                Intrinsics = new IntrinsicsInfo { Fx = spec.Fx, Fy = spec.Fy, Cx = spec.Cx, Cy = spec.Cy },
                HeightM = c.Camera.transform.position.y,
                StaticPose = new SitePose
                {
                    Position = new[] { site.x, site.y, site.z },
                    Rotation = SiteFrame.CameraRotation(c.Camera.transform.rotation),
                },
            };
        }

        void WriteManifest() => EpisodeWriter.WriteManifest(OutDir, Manifest());

        /// <summary>Splits by episode: every high drone episode is test (unseen camera height), then 1 in 10 val and 1 in 10 test.</summary>
        ManifestInfo Manifest()
        {
            var splits = new Dictionary<string, List<string>>
            {
                ["train"] = new List<string>(), ["val"] = new List<string>(), ["test"] = new List<string>(),
            };
            for (int i = 0; i < _ids.Count; i++)
            {
                var id = _ids[i];
                string split = _highDrone.Contains(id) || i % 10 == 9 ? "test" : i % 10 == 4 ? "val" : "train";
                splits[split].Add(id);
            }
            var manifest = new ManifestInfo
            {
                Dataset = Dataset,
                Created = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
                SimGitSha = SimGitSha,
                GeneratorConfig = new Dictionary<string, object>
                {
                    ["scene"] = gameObject.scene.name, ["seed"] = Seed, ["clips"] = Clips, ["stills"] = Stills,
                    ["fall_share"] = FallShare, ["clip_seconds"] = ClipSeconds, ["fps"] = Fps, ["image_every"] = ImageEvery,
                    ["still_drones"] = StillDrones, ["fixed_cameras"] = FixedCameras.Select(c => c.name).ToArray(),
                    ["fixed_label_range_m"] = FixedLabelRangeM,
                    ["labels"] = "frames with an image: everyone in view (fixed cameras up to fixed_label_range_m); "
                               + $"frames without one: only people within {FocusLabelRadiusM} m of the episode's spot (where any fall happens)",
                    ["crowd"] = "BakedCrowd: main stage Golden Circle and general area only; baked Rocketbox flipbooks "
                              + $"({string.Join(", ", Crowd.States)}, {Crowd.FramesPerClip} frames at {Crowd.BakeFps} fps, ping-pong); "
                              + "people placed by their pose's floor footprint, no overlap; density_target scales BakedCrowd.TargetDensity",
                    ["drone_heights_m"] = "46-56 (70%) or 65-75 (30%); in held-out episodes (HighDroneShare) every drone at 110-125 m, test split only; pitch 60-90 deg; vfov 25 deg (35 above 100 m)",
                    ["fallers"] = "PersonAgent with the Mixamo fall clip; stills: 1-3 already lying, clips: one fall in 65%",
                    ["time_of_day"] = "night only (the scene has no day setup yet)",
                    ["bbox"] = "bounds: extent of a vertex subsample plus extremes of the posed mesh, clipped; occlusion ignored",
                    ["visible_frac"] = "share of the 17 keypoints inside the image and not occluded (no mask pass yet)",
                    ["occlusion"] = "raycast against the world and PersonAgent capsules, plus vertical cylinders (r 0.22 m, 1.75 m) for baked people",
                },
                Splits = splits,
                TestHoldout = new TestHoldoutInfo { CameraHeightM = new List<float[]> { new[] { 90f, 130f } } },
            };
            if (Views.Count > 0)
            {
                manifest.GeneratorConfig["clip_cameras"] = "final drone positions (config/): the counting drone above the spot "
                    + "and a patrol drone holding at a stop that sees it, 2560x1440; images at the sensor's fps for the counting drone, "
                    + (PatrolImageFps > 0f ? $"at {PatrolImageFps} fps for the patrol drone" : "and for the patrol drone");
                manifest.GeneratorConfig.Remove("drone_heights_m");
                manifest.TestHoldout = new TestHoldoutInfo();  // no unseen height at the final positions
            }
            return manifest;
        }

        static float Lerp(System.Random rng, float a, float b) => a + (float)rng.NextDouble() * (b - a);
    }
}
