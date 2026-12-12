using System.Collections.Generic;
using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

namespace FestPulse.Sim.Tests
{
    // EpisodeWriter lays out one episode in the training-data format (docs/architecture.md section 11).
    public class EpisodeWriterTests
    {
        string _root;

        [SetUp] public void SetUp() => _root = Path.Combine(Path.GetTempPath(), "fp-writer-" + System.Guid.NewGuid());
        [TearDown] public void TearDown() { if (Directory.Exists(_root)) Directory.Delete(_root, true); }

        static ManifestInfo Manifest() => new ManifestInfo
        {
            Dataset = "fp-synth-test", Created = "2026-12-12T12:00:00Z", SimGitSha = "abc123",
            GeneratorConfig = new Dictionary<string, object> { ["seed"] = 1 },
            Splits = new Dictionary<string, List<string>> { ["train"] = new List<string> { "ep-0001" } },
        };

        static EpisodeInfo Episode() => new EpisodeInfo
        {
            EpisodeId = "ep-0001", Kind = "clip", Seed = 7, Zone = "main-front", DurationS = 0.2f, Fps = 10f,
            ImageEvery = 2, Conditions = new ConditionsInfo { TimeOfDay = "day" },
            Cameras = new List<CameraInfo>
            {
                new CameraInfo { SensorId = "c0", Kind = "fixed", Modality = "rgb", Width = 1280, Height = 720,
                                 Intrinsics = new IntrinsicsInfo { Fx = 1000f, Fy = 1000f, Cx = 640f, Cy = 360f },
                                 HeightM = 10f },
            },
        };

        static FrameLabel OnePerson() => new FrameLabel
        {
            Pose = new SitePose { Position = new[] { 1.234f, 3f, 2f }, Rotation = new[] { -0.707107f, 0f, 0f, 0.707107f } },
            People = new List<PersonLabel>
            {
                new PersonLabel
                {
                    Pid = 7, Bbox = new[] { 614.754f, 309.49f, 665.25f, 410.51f }, VisibleFrac = 15f / 17f,
                    Ground = new[] { 3.004f, 20f }, Head = null, Posture = "upright", Activity = "walking",
                    Kp = Enumerable.Repeat(new[] { 640f, 360f, 2f }, 17).ToArray(),
                },
            },
        };

        [Test]
        public void WritesManifestEpisodeLabelsAndFramesInTheSection11Layout()
        {
            using (var w = new EpisodeWriter(_root, Manifest(), Episode()))
            {
                w.WriteFrame("c0", 0, 0f, OnePerson(), jpeg: new byte[] { 0xFF, 0xD8, 0xFF, 0xD9 });
                w.WriteFrame("c0", 1, 0.1f, OnePerson(), jpeg: null);
            }

            var manifest = JObject.Parse(File.ReadAllText(Path.Combine(_root, "manifest.json")));
            Assert.That((int)manifest["label_schema"], Is.EqualTo(1));
            Assert.That((string)manifest["keypoint_format"], Is.EqualTo("coco17"));
            Assert.That((string)manifest["splits"]["train"][0], Is.EqualTo("ep-0001"));

            var ep = Path.Combine(_root, "episodes", "ep-0001");
            var episode = JObject.Parse(File.ReadAllText(Path.Combine(ep, "episode.json")));
            Assert.That((float)episode["duration_s"], Is.EqualTo(0.2f));
            Assert.That((float)episode["cameras"][0]["height_m"], Is.EqualTo(10f));
            Assert.That(episode["cameras"][0]["static_pose"].Type, Is.EqualTo(JTokenType.Null));

            var lines = File.ReadAllLines(Path.Combine(ep, "cams", "c0", "labels.jsonl"));
            Assert.That(lines.Length, Is.EqualTo(2));
            var first = JObject.Parse(lines[0]);
            Assert.That((int)first["frame_idx"], Is.EqualTo(0));
            Assert.That((bool)first["has_image"], Is.True);
            Assert.That((bool)JObject.Parse(lines[1])["has_image"], Is.False);

            var person = first["people"][0];
            Assert.That((string)person["bbox_source"], Is.EqualTo("bounds"));
            Assert.That(person["head"].Type, Is.EqualTo(JTokenType.Null));
            Assert.That(person["kp"][0][2].Type, Is.EqualTo(JTokenType.Integer));

            Assert.That(File.Exists(Path.Combine(ep, "cams", "c0", "frames", "000000.jpg")), Is.True);
            Assert.That(File.Exists(Path.Combine(ep, "cams", "c0", "frames", "000001.jpg")), Is.False);
        }

        [Test]
        public void ALabelLineCanBeReadWhileTheEpisodeIsStillBeingWritten()
        {
            using (var w = new EpisodeWriter(_root, Manifest(), Episode()))
            {
                w.WriteFrame("c0", 0, 0f, OnePerson(), jpeg: null);

                var labels = Path.Combine(_root, "episodes", "ep-0001", "cams", "c0", "labels.jsonl");
                using (var stream = new FileStream(labels, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (var reader = new StreamReader(stream))
                    Assert.That(reader.ReadToEnd(), Does.EndWith("}\n"));
            }
        }

        [Test]
        public void RoundsPositionsToCentimetresAndPixelsToHundredths()
        {
            using (var w = new EpisodeWriter(_root, Manifest(), Episode()))
                w.WriteFrame("c0", 0, 0f, OnePerson(), jpeg: null);

            var line = JObject.Parse(File.ReadLines(Path.Combine(_root, "episodes", "ep-0001", "cams", "c0", "labels.jsonl")).First());
            var person = line["people"][0];
            Assert.That((float)line["pose"]["position"][0], Is.EqualTo(1.23f));
            Assert.That((float)person["ground"][0], Is.EqualTo(3.0f));
            Assert.That((float)person["bbox"][0], Is.EqualTo(614.75f));
            Assert.That((float)person["visible_frac"], Is.EqualTo(0.88f));
        }
    }
}
