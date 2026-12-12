using System;
using System.Collections;
using System.Collections.Generic;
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
    }

    /// <summary>
    /// Records one clip episode in play mode: a fixed time step of 1/fps, a warm-up so animations
    /// and auto-exposure settle, then per frame every camera is labelled (FrameLabeler) and, every
    /// ImageEvery frames, its image is saved. Images and labels are taken at the end of the same
    /// frame, so they show the same instant. Started by the editor menu (FestPulse > Export Sample Episode).
    /// </summary>
    public class EpisodeRecorder : MonoBehaviour
    {
        public CrowdSpawner Crowd;
        public List<CaptureCamera> Cameras = new List<CaptureCamera>();
        public int Width = 1280, Height = 720;
        public float Fps = 10f;
        public int LabelFrames = 40;
        public int ImageEvery = 2;
        public int JpegQuality = 90;
        public float WarmupSeconds = 3f;
        public string EpisodeId = "ep-0001";
        public string Zone = "main-front";

        public bool IsRecording { get; private set; }

        public void Record(string datasetRoot, string simGitSha, Action done)
        {
            if (IsRecording) return;
            StartCoroutine(Run(datasetRoot, simGitSha, done));
        }

        IEnumerator Run(string datasetRoot, string simGitSha, Action done)
        {
            IsRecording = true;
            Time.captureDeltaTime = 1f / Fps;  // deterministic steps, independent of render speed

            var targets = new Dictionary<CaptureCamera, RenderTexture>();
            foreach (var c in Cameras)
            {
                var rt = new RenderTexture(Width, Height, 24, GraphicsFormat.R8G8B8A8_SRGB);
                c.Camera.targetTexture = rt;
                c.Camera.enabled = true;
                targets[c] = rt;
            }
            var readback = new Texture2D(Width, Height, TextureFormat.RGB24, false);

            for (int i = 0; i < Mathf.CeilToInt(WarmupSeconds * Fps); i++) yield return null;

            var people = Crowd.People;
            var occlusion = new SceneOcclusion(people);
            using (var writer = new EpisodeWriter(datasetRoot, Manifest(simGitSha), Episode()))
            {
                for (int frame = 0; frame < LabelFrames; frame++)
                {
                    yield return new WaitForEndOfFrame();
                    var snapshots = people.Select(p => p.Snapshot()).ToList();
                    foreach (var c in Cameras)
                    {
                        var label = FrameLabeler.Label(Spec(c.Camera), snapshots, occlusion);
                        byte[] jpeg = null;
                        if (frame % ImageEvery == 0)
                        {
                            var previous = RenderTexture.active;
                            RenderTexture.active = targets[c];
                            readback.ReadPixels(new Rect(0, 0, Width, Height), 0, 0);
                            readback.Apply(false);
                            RenderTexture.active = previous;
                            jpeg = readback.EncodeToJPG(JpegQuality);
                        }
                        writer.WriteFrame(c.SensorId, frame, frame / Fps, label, jpeg);
                    }
                    yield return null;  // advance exactly one step (1 / Fps)
                }
            }

            foreach (var c in Cameras) { c.Camera.enabled = false; c.Camera.targetTexture = null; }
            foreach (var rt in targets.Values) rt.Release();
            Destroy(readback);
            Time.captureDeltaTime = 0f;
            IsRecording = false;
            Debug.Log($"[EpisodeRecorder] wrote {EpisodeId}: {Cameras.Count} cameras x {LabelFrames} label frames to {datasetRoot}");
            done?.Invoke();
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
            Dataset = "fp-synth-sample",
            Created = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            SimGitSha = simGitSha,
            GeneratorConfig = new Dictionary<string, object>
            {
                ["scene"] = gameObject.scene.name,
                ["crowd_seed"] = Crowd.Seed, ["crowd_count"] = Crowd.Count,
                ["dancing_share"] = Crowd.DancingShare, ["idle_share"] = Crowd.IdleShare,
                ["warmup_s"] = WarmupSeconds,
                ["site_origin"] = "Unity world origin; geo_origin is fixed in ticket A3 (config/site.yaml)",
                ["bbox"] = "bounds: extent of the posed skinned mesh projected to the image, clipped; occlusion ignored",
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
            Conditions = new ConditionsInfo { TimeOfDay = "day" },
            Cameras = Cameras.Select(c =>
            {
                var spec = Spec(c.Camera);
                var site = SiteFrame.ToSite(c.Camera.transform.position);
                return new CameraInfo
                {
                    SensorId = c.SensorId, Kind = c.Kind, Modality = "rgb", Width = Width, Height = Height,
                    Intrinsics = new IntrinsicsInfo { Fx = spec.Fx, Fy = spec.Fy, Cx = spec.Cx, Cy = spec.Cy },
                    HeightM = c.Camera.transform.position.y,
                    StaticPose = new SitePose  // no camera moves in this episode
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
