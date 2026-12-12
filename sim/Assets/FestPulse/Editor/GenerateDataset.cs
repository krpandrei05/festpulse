using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using FestPulse.Sim.Runtime;
using UnityEditor;
using UnityEngine;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// FestPulse > Generate Dataset: plays FestivalSite with the live demo and the Animator crowd
    /// switched off, runs a DatasetGenerator with the baked crowd, and leaves play mode when done.
    /// Output: sim/Recordings/datasets/{name}/ (git-ignored). The scene is not saved; the switched-off
    /// objects come back when play mode ends.
    /// </summary>
    [InitializeOnLoad]
    public static class GenerateDataset
    {
        const string PendingKey = "FestPulse.GenerateDataset.Pending";
        const string RestoreKey = "FestPulse.GenerateDataset.Restore";
        static readonly string[] SwitchedOff = { "LiveDemo", "Crowd" };

        static string RepoRoot => Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));

        static GenerateDataset() => EditorApplication.playModeStateChanged += OnPlayModeChanged;

        [MenuItem("FestPulse/Generate Dataset/Sample (2 clips, 4 stills)")]
        public static void Sample() => Start("fp-synth-v1-sample", clips: 2, stills: 4);

        [MenuItem("FestPulse/Generate Dataset/fp-synth-v1 (40 clips, 150 stills)")]
        public static void Full() => Start("fp-synth-v1", clips: 40, stills: 150);

        static void Start(string name, int clips, int stills)
        {
            if (EditorApplication.isPlaying) { Debug.LogError("[GenerateDataset] leave play mode first"); return; }
            var outDir = Path.Combine(RepoRoot, "sim", "Recordings", "datasets", name);
            if (Directory.Exists(outDir)) Directory.Delete(outDir, true);
            foreach (var n in SwitchedOff) { var go = GameObject.Find(n); if (go != null) go.SetActive(false); }
            SessionState.SetString(PendingKey, $"{name}|{clips}|{stills}");
            SessionState.SetBool(RestoreKey, true);
            EditorApplication.EnterPlaymode();
        }

        static void OnPlayModeChanged(PlayModeStateChange change)
        {
            if (change == PlayModeStateChange.EnteredEditMode && SessionState.GetBool(RestoreKey, false))
            {
                SessionState.SetBool(RestoreKey, false);
                foreach (var go in Resources.FindObjectsOfTypeAll<GameObject>())
                    if (SwitchedOff.Contains(go.name) && go.scene.IsValid()) go.SetActive(true);
                return;
            }
            var pending = SessionState.GetString(PendingKey, "");
            if (change != PlayModeStateChange.EnteredPlayMode || pending == "") return;
            SessionState.SetString(PendingKey, "");
            var parts = pending.Split('|');

            var spawner = Resources.FindObjectsOfTypeAll<CrowdSpawner>().First(s => s.gameObject.scene.IsValid());
            foreach (var cam in Object.FindObjectsByType<Camera>(FindObjectsSortMode.None)) cam.enabled = false;  // no Game view cost

            var root = new GameObject("DatasetGenerator");
            var crowd = root.AddComponent<BakedCrowd>();
            crowd.Avatars = spawner.Avatars;
            crowd.MaleController = spawner.MaleController;
            crowd.FemaleController = spawner.FemaleController;
            var generator = root.AddComponent<DatasetGenerator>();
            generator.Crowd = crowd;
            generator.Avatars = spawner.Avatars;
            generator.MaleController = spawner.MaleController;
            generator.FemaleController = spawner.FemaleController;
            generator.DroneTemplate = Find("drone-t1-rgb");
            generator.FixedCameras = new[] { Find("cam-foh-1"), Find("cam-pole-2"), Find("cam-pole-3") };
            generator.Dataset = parts[0];
            generator.Clips = int.Parse(parts[1]);
            generator.Stills = int.Parse(parts[2]);
            generator.OutDir = Path.Combine(RepoRoot, "sim", "Recordings", "datasets", parts[0]);
            generator.SimGitSha = GitHead.Read(RepoRoot);
            generator.Finished = () => EditorApplication.ExitPlaymode();
            Debug.Log($"[GenerateDataset] {parts[0]}: {generator.Clips} clips, {generator.Stills} stills -> {generator.OutDir}");
        }

        static Camera Find(string name) =>
            Resources.FindObjectsOfTypeAll<Camera>().First(c => c.name == name && c.gameObject.scene.IsValid());
    }
}
