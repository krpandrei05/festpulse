using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using Newtonsoft.Json.Serialization;

namespace FestPulse.Sim.Data
{
    // Field names follow docs/architecture.md section 11 through a snake_case naming strategy
    // (DurationS -> duration_s). fp_contracts.dataset (Python) is the reference schema.

    public sealed class ManifestInfo
    {
        public int LabelSchema = 1;
        public string Dataset;
        public string Created;  // ISO 8601, UTC
        public string SimGitSha;
        public Dictionary<string, object> GeneratorConfig = new Dictionary<string, object>();
        public List<string> Classes = new List<string> { "person", "person_down" };
        public string KeypointFormat = "coco17";
        public Dictionary<string, List<string>> Splits = new Dictionary<string, List<string>>();
        public TestHoldoutInfo TestHoldout = new TestHoldoutInfo();
    }

    public sealed class TestHoldoutInfo
    {
        public List<string> Zones = new List<string>();
        public List<string> TimeOfDay = new List<string>();
        public List<float[]> CameraHeightM = new List<float[]>();
    }

    public sealed class EpisodeInfo
    {
        public string EpisodeId;
        public string Kind;  // "still" | "clip"
        public int Seed;
        public string Zone;
        public float DurationS;
        public float Fps;
        public int ImageEvery = 5;
        public ConditionsInfo Conditions = new ConditionsInfo();
        public List<CameraInfo> Cameras = new List<CameraInfo>();
        public List<Dictionary<string, object>> Events = new List<Dictionary<string, object>>();
        public StageInfo Stage;
    }

    public sealed class ConditionsInfo
    {
        public string TimeOfDay = "day";
        public bool StageLights, Lasers, Strobe;
        public float Smoke;
        public float? DensityTarget;
        public string ClothingVariant;
    }

    public sealed class CameraInfo
    {
        public string SensorId;
        public string Kind;      // "fixed" | "drone" | "tethered"
        public string Modality;  // "rgb" | "thermal"
        public int Width, Height;
        public IntrinsicsInfo Intrinsics;
        public float HeightM;
        public SitePose StaticPose;  // null when the camera moves
        [JsonProperty(NullValueHandling = NullValueHandling.Ignore)]
        public int? ImageEvery;      // only for a camera with its own rate; else the episode's
    }

    public sealed class IntrinsicsInfo
    {
        public float Fx, Fy, Cx, Cy;
    }

    public sealed class StageInfo
    {
        public string StageId;
        public List<float> DropTimesS = new List<float>();
    }

    /// <summary>
    /// Writes one episode: manifest.json at the dataset root, episode.json, then one labels.jsonl
    /// line (and optionally one JPEG) per camera frame. Dispose to flush and close the label files.
    /// </summary>
    public sealed class EpisodeWriter : IDisposable
    {
        static readonly JsonSerializerSettings Settings = new JsonSerializerSettings
        {
            ContractResolver = new DefaultContractResolver { NamingStrategy = new SnakeCaseNamingStrategy() },
            Formatting = Formatting.Indented,
        };

        readonly string _episodeDir;
        readonly Dictionary<string, StreamWriter> _labels = new Dictionary<string, StreamWriter>();

        /// <summary>Rewrites episode.json, for what is only known at the end of a live recording.</summary>
        public void UpdateEpisode(EpisodeInfo episode) =>
            File.WriteAllText(Path.Combine(_episodeDir, "episode.json"), JsonConvert.SerializeObject(episode, Settings));

        /// <summary>Rewrites manifest.json, for a dataset whose splits are known only after its last episode.</summary>
        public static void WriteManifest(string datasetRoot, ManifestInfo manifest) =>
            File.WriteAllText(Path.Combine(datasetRoot, "manifest.json"), JsonConvert.SerializeObject(manifest, Settings));

        public EpisodeWriter(string datasetRoot, ManifestInfo manifest, EpisodeInfo episode)
        {
            _episodeDir = Path.Combine(datasetRoot, "episodes", episode.EpisodeId);
            Directory.CreateDirectory(_episodeDir);
            File.WriteAllText(Path.Combine(datasetRoot, "manifest.json"), JsonConvert.SerializeObject(manifest, Settings));
            File.WriteAllText(Path.Combine(_episodeDir, "episode.json"), JsonConvert.SerializeObject(episode, Settings));
        }

        /// <param name="jpeg">Encoded frame, or null for a labels-only frame (has_image false).</param>
        public void WriteFrame(string sensorId, int frameIdx, float t, FrameLabel label, byte[] jpeg)
        {
            var camDir = Path.Combine(_episodeDir, "cams", sensorId);
            if (!_labels.TryGetValue(sensorId, out var writer))
            {
                Directory.CreateDirectory(Path.Combine(camDir, "frames"));
                // AutoFlush: a live reader (ml/demo/server.py --live) must see each line at once.
                writer = new StreamWriter(Path.Combine(camDir, "labels.jsonl"), false, new UTF8Encoding(false))
                    { NewLine = "\n", AutoFlush = true };
                _labels[sensorId] = writer;
            }
            if (jpeg != null)
                File.WriteAllBytes(Path.Combine(camDir, "frames", $"{frameIdx:D6}.jpg"), jpeg);

            var line = new JObject
            {
                ["frame_idx"] = frameIdx,
                ["t"] = Math.Round((double)t, 3),
                ["has_image"] = jpeg != null,
                ["pose"] = new JObject
                {
                    ["position"] = Rounded(label.Pose.Position, 2),
                    ["rotation"] = Rounded(label.Pose.Rotation, 5),
                },
                ["people"] = new JArray(label.People.Select(PersonJson)),
            };
            writer.WriteLine(line.ToString(Formatting.None));
        }

        static JObject PersonJson(PersonLabel p) => new JObject
        {
            ["pid"] = p.Pid,
            ["bbox"] = Rounded(p.Bbox, 2),
            ["bbox_source"] = "bounds",
            ["visible_frac"] = Math.Round((double)p.VisibleFrac, 2),
            ["ground"] = Rounded(p.Ground, 2),
            ["head"] = p.Head == null ? JValue.CreateNull() : (JToken)Rounded(p.Head, 2),
            ["posture"] = p.Posture,
            ["activity"] = p.Activity,
            ["kp"] = new JArray(p.Kp.Select(k => new JArray(Math.Round((double)k[0], 2), Math.Round((double)k[1], 2), (int)k[2]))),
        };

        static JArray Rounded(float[] values, int digits) =>
            new JArray(values.Select(v => (object)Math.Round((double)v, digits)));

        public void Dispose()
        {
            foreach (var w in _labels.Values) w.Dispose();
            _labels.Clear();
        }
    }
}
