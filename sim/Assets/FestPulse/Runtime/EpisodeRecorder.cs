using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using UnityEngine;
using UnityEngine.Experimental.Rendering;

namespace FestPulse.Sim.Runtime
{
    [Serializable]
    public class CaptureCamera
    {
        public string SensorId = "c0";
        public string Kind = "fixed";  // "fixed" | "drone" | "tethered"
        public Camera Camera;
        [Tooltip("Images per second (fps of the sensor in config/sensors.yaml); 0: every ImageEvery-th label frame.")]
        public float ImageFps;
    }

    /// <summary>
    /// Records one clip episode in play mode: a fixed time step, a warm-up so animations and
    /// auto-exposure settle, then per label frame every camera is labelled (FrameLabeler) and, at its
    /// own rate (ImageSchedule), its image is saved. Images and labels are taken at the end of the same
    /// frame, so they show the same instant. A clip of LabelFrames frames is started by the editor
    /// menu (FestPulse > Export Sample Episode). A Live recorder starts with Play and writes until
    /// Play stops, into Recordings/live/, for ml/demo/server.py --live to follow.
    /// </summary>
    public class EpisodeRecorder : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        public Moshpit Pit;  // optional
        public Fight Brawl;  // optional
        public List<CaptureCamera> Cameras = new List<CaptureCamera>();
        public int Width = 1280, Height = 720;
        public float Fps = 10f;
        public int LabelFrames = 40;
        public int ImageEvery = 2;
        public int JpegQuality = 90;
        public float WarmupSeconds = 3f;
        public string EpisodeId = "ep-0001";
        public string Zone = "main-front";
        public string TimeOfDay = "day";
        public bool StageLights;

        [Header("Live")]
        public bool Live;
        [Tooltip("Rendered (and simulated) frames per label frame in a live recording.")]
        public int LiveStepsPerLabel = 2;

        public bool IsRecording { get; private set; }

        EpisodeWriter _writer;
        EpisodeInfo _episode;
        int _written;

        void Start()
        {
            if (!Live) return;
            var sim = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            var root = Path.Combine(sim, "Recordings", "live");
            // The same folder every run, so the server command never changes; the last run is kept.
            if (Directory.Exists(root))
            {
                try { Directory.Move(root, root + "-" + DateTime.Now.ToString("HHmmss")); }
                catch (IOException e)
                {
                    Debug.LogError($"[EpisodeRecorder] cannot move the previous {root} ({e.Message}): stop the demo server, then press Play again");
                    return;
                }
            }
            // The Game view usually has no focus while the control screen is watched.
            Application.runInBackground = true;
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = Mathf.RoundToInt(Fps * LiveStepsPerLabel);
            EpisodeId = "ep-live";
            Record(root, GitHead.Read(Path.GetFullPath(Path.Combine(sim, ".."))), null);
        }

        void OnDestroy() => Close();

        public void Record(string datasetRoot, string simGitSha, Action done)
        {
            if (IsRecording) return;
            StartCoroutine(Run(datasetRoot, simGitSha, done));
        }

        IEnumerator Run(string datasetRoot, string simGitSha, Action done)
        {
            IsRecording = true;
            int steps = Live ? LiveStepsPerLabel : 1;
            Time.captureDeltaTime = 1f / (Fps * steps);  // deterministic steps, independent of render speed

            var targets = new Dictionary<CaptureCamera, RenderTexture>();
            foreach (var c in Cameras)
            {
                var rt = new RenderTexture(Width, Height, 24, GraphicsFormat.R8G8B8A8_SRGB);
                c.Camera.targetTexture = rt;
                c.Camera.enabled = true;
                targets[c] = rt;
            }
            var readback = new Texture2D(Width, Height, TextureFormat.RGB24, false);

            var people = Crowd.People;
            var occlusion = new SceneOcclusion(people);
            _episode = Episode();
            if (Live)
            {
                _writer = new EpisodeWriter(datasetRoot, Manifest(simGitSha), _episode);  // before the server starts
                Debug.Log($"[EpisodeRecorder] live: {Path.Combine(datasetRoot, "episodes", EpisodeId)}");
            }

            for (int i = 0; i < Mathf.CeilToInt(WarmupSeconds * Fps * steps); i++) yield return null;
            if (!Live) _writer = new EpisodeWriter(datasetRoot, Manifest(simGitSha), _episode);

            for (_written = 0; Live || _written < LabelFrames; )
            {
                int frame = _written;
                // The capture cameras render only the frames whose image is kept.
                foreach (var c in Cameras) c.Camera.enabled = Due(c, frame) && (!Live || Watching(c.Camera));
                yield return new WaitForEndOfFrame();
                var snapshots = people.Select(p => p.Snapshot(precise: !Live || p.Precise)).ToList();
                foreach (var c in Cameras)
                {
                    var label = FrameLabeler.Label(Spec(c.Camera), snapshots, occlusion);
                    byte[] jpeg = null;
                    if (Due(c, frame) && (!Live || Watching(c.Camera)))
                    {
                        var previous = RenderTexture.active;
                        RenderTexture.active = targets[c];
                        readback.ReadPixels(new Rect(0, 0, Width, Height), 0, 0);
                        readback.Apply(false);
                        RenderTexture.active = previous;
                        jpeg = readback.EncodeToJPG(JpegQuality);
                    }
                    _writer.WriteFrame(c.SensorId, frame, frame / Fps, label, jpeg);  // JPEG first, then its line
                }
                if (Live) { NoteFalls(people, frame); NotePit(frame); NoteFight(frame); }
                _written++;
                for (int s = 0; s < steps; s++) yield return null;  // advance exactly 1 / Fps
            }

            foreach (var c in Cameras) { c.Camera.enabled = false; c.Camera.targetTexture = null; }
            foreach (var rt in targets.Values) rt.Release();
            Destroy(readback);
            Close();
            Debug.Log($"[EpisodeRecorder] wrote {EpisodeId}: {Cameras.Count} cameras x {LabelFrames} label frames to {datasetRoot}");
            done?.Invoke();
        }

        int Every(CaptureCamera c) => ImageSchedule.Every(Fps, c.ImageFps, ImageEvery);

        bool Due(CaptureCamera c, int frame) => frame % Every(c) == 0;

        readonly HashSet<int> _fallen = new HashSet<int>();

        /// <summary>Adds the event of a scripted fall the first label frame after it happens.</summary>
        void NoteFalls(IReadOnlyList<PersonAgent> people, int frame)
        {
            foreach (var p in people)
            {
                if (p.FellAt < 0f || !_fallen.Add(p.Pid)) continue;
                _episode.Events.Add(new Dictionary<string, object>
                {
                    ["type"] = "fallen_person",
                    ["t_start"] = Math.Round(frame / (double)Fps, 1),
                    ["center"] = SiteFrame.Ground(p.Pelvis),
                    ["person_ids"] = new[] { p.Pid },
                });
                _writer.UpdateEpisode(_episode);
            }
        }

        Dictionary<string, object> _pitEvent;  // the running pit's event

        /// <summary>Adds a moshpit_normal event when the scripted pit starts and ends it when it stops.</summary>
        void NotePit(int frame)
        {
            bool running = Pit != null && Pit.Running;
            if (running == (_pitEvent != null)) return;
            var t = Math.Round(frame / (double)Fps, 1);
            if (running)
            {
                _pitEvent = new Dictionary<string, object>
                {
                    ["type"] = "moshpit_normal",
                    ["t_start"] = t,
                    ["center"] = SiteFrame.Ground(Crowd.PitCentreWorld),
                    ["radius_m"] = Math.Round((double)Crowd.PitRadius, 1),
                    ["person_ids"] = Crowd.Moshers.Select(p => p.Pid).ToArray(),
                };
                _episode.Events.Add(_pitEvent);
            }
            else { _pitEvent["t_end"] = t; _pitEvent = null; }
            _writer.UpdateEpisode(_episode);
        }

        Dictionary<string, object> _fightEvent;  // the running fight's event

        /// <summary>Adds a fight event when the scripted fight starts and ends it when it stops.</summary>
        void NoteFight(int frame)
        {
            bool running = Brawl != null && Brawl.Running;
            if (running == (_fightEvent != null)) return;
            var t = Math.Round(frame / (double)Fps, 1);
            if (running)
            {
                _fightEvent = new Dictionary<string, object>
                {
                    ["type"] = "fight",
                    ["t_start"] = t,
                    ["center"] = SiteFrame.Ground(Crowd.FightCentreWorld),
                    ["person_ids"] = Crowd.Fighters.Select(p => p.Pid).ToArray(),
                };
                _episode.Events.Add(_fightEvent);
            }
            else { _fightEvent["t_end"] = t; _fightEvent = null; }
            _writer.UpdateEpisode(_episode);
        }

        /// <summary>
        /// Whether a live recording keeps this camera's images now. A patrolling drone's are kept only
        /// while it holds still over an event: the tracker does not compensate camera motion, and the
        /// moving view raised false fights.
        /// </summary>
        static bool Watching(Camera camera)
        {
            var drone = camera.GetComponentInParent<DronePatrol>();
            return drone == null || !drone.Flies || drone.OnStation;
        }

        /// <summary>Ends the recording; a live one now knows its duration and events.</summary>
        void Close()
        {
            if (!IsRecording) return;
            IsRecording = false;
            Time.captureDeltaTime = 0f;
            if (_writer == null) return;
            if (Live)
            {
                _episode.DurationS = _written / Fps;
                _writer.UpdateEpisode(_episode);
                Debug.Log($"[EpisodeRecorder] live recording closed: {_written} label frames");
            }
            _writer.Dispose();
            _writer = null;
        }

        /// <summary>Pinhole model of a Unity camera rendering Width x Height (vertical FOV, square pixels).</summary>
        CameraSpec Spec(Camera cam)
        {
            float fy = Height * 0.5f / Mathf.Tan(cam.fieldOfView * 0.5f * Mathf.Deg2Rad);
            return new CameraSpec(cam.transform.position, cam.transform.rotation, Width, Height,
                                  fy, fy, Width * 0.5f, Height * 0.5f);
        }

        ManifestInfo Manifest(string simGitSha) => new ManifestInfo
        {
            Dataset = Live ? "fp-synth-live" : "fp-synth-sample",
            Created = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            SimGitSha = simGitSha,
            GeneratorConfig = new Dictionary<string, object>
            {
                ["scene"] = gameObject.scene.name,
                ["crowd_seed"] = Crowd.Seed, ["crowd_count"] = Crowd.Count,
                ["dancing_share"] = Crowd.DancingShare, ["idle_share"] = Crowd.IdleShare,
                ["warmup_s"] = WarmupSeconds,
                ["site_origin"] = "Unity world origin; geo_origin is fixed in ticket A3 (config/site.yaml)",
                ["bbox"] = Live
                    ? "bounds: live recording, extent of the padded keypoints (skinned mesh only for the scripted fall); occlusion ignored"
                    : "bounds: extent of the posed skinned mesh projected to the image, clipped; occlusion ignored",
                ["visible_frac"] = "share of the 17 keypoints inside the image and not occluded (no mask pass yet)",
                ["occlusion"] = "raycast against other people's capsules and the world; self-occlusion not modelled",
                ["face_keypoints"] = "head-bone offsets measured on one avatar (Rocketbox has no face bones)",
            },
            Splits = new Dictionary<string, List<string>>
            {
                ["train"] = new List<string> { EpisodeId }, ["val"] = new List<string>(), ["test"] = new List<string>(),
            },
        };

        EpisodeInfo Episode() => new EpisodeInfo
        {
            EpisodeId = EpisodeId, Kind = "clip", Seed = Crowd.Seed, Zone = Zone,
            DurationS = LabelFrames / Fps, Fps = Fps, ImageEvery = ImageEvery,
            Conditions = new ConditionsInfo { TimeOfDay = TimeOfDay, StageLights = StageLights },
            Cameras = Cameras.Select(c =>
            {
                var spec = Spec(c.Camera);
                var site = SiteFrame.ToSite(c.Camera.transform.position);
                return new CameraInfo
                {
                    SensorId = c.SensorId, Kind = c.Kind, Modality = "rgb", Width = Width, Height = Height,
                    ImageEvery = ImageSchedule.Override(Every(c), ImageEvery),
                    Intrinsics = new IntrinsicsInfo { Fx = spec.Fx, Fy = spec.Fy, Cx = spec.Cx, Cy = spec.Cy },
                    HeightM = c.Camera.transform.position.y,
                    // A patrolling drone moves: every label line carries its pose instead.
                    StaticPose = c.Camera.GetComponentInParent<DronePatrol>() is DronePatrol d && d.Flies ? null : new SitePose
                    {
                        Position = new[] { site.x, site.y, site.z },
                        Rotation = SiteFrame.CameraRotation(c.Camera.transform.rotation),
                    },
                };
            }).ToList(),
            Stage = new StageInfo { StageId = "main" },
        };
    }
}
