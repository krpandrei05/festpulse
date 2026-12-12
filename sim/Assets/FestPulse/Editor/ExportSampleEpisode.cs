using System.IO;
using FestPulse.Sim.Runtime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// FestPulse > Export Sample Episode: opens the slice scene, enters play mode, records one
    /// episode into contracts/dataset-sample/ (replacing what was there) and leaves play mode.
    /// Check it with: python -m fp_contracts.check_dataset contracts/dataset-sample --draw OUT
    /// </summary>
    [InitializeOnLoad]
    public static class ExportSampleEpisode
    {
        const string Scene = "Assets/FestPulse/Scenes/FestivalSlice.unity";
        const string PendingKey = "FestPulse.ExportSampleEpisode.Pending";

        static string RepoRoot => Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));
        static string OutDir => Path.Combine(RepoRoot, "contracts", "dataset-sample");

        static ExportSampleEpisode() => EditorApplication.playModeStateChanged += OnPlayModeChanged;

        [MenuItem("FestPulse/Export Sample Episode")]
        public static void Export()
        {
            if (EditorApplication.isPlaying) { Debug.LogError("[Export] leave play mode first"); return; }
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            EditorSceneManager.OpenScene(Scene);
            if (Directory.Exists(OutDir)) Directory.Delete(OutDir, true);
            SessionState.SetBool(PendingKey, true);
            EditorApplication.EnterPlaymode();
        }

        static void OnPlayModeChanged(PlayModeStateChange change)
        {
            if (change != PlayModeStateChange.EnteredPlayMode || !SessionState.GetBool(PendingKey, false)) return;
            SessionState.SetBool(PendingKey, false);
            var recorder = Object.FindFirstObjectByType<EpisodeRecorder>();
            if (recorder == null) { Debug.LogError("[Export] no EpisodeRecorder in the scene"); EditorApplication.ExitPlaymode(); return; }
            recorder.Record(OutDir, GitHead(), () => EditorApplication.ExitPlaymode());
        }

        /// <summary>Commit id of the checked-out branch, read from .git without running git.</summary>
        static string GitHead()
        {
            try
            {
                var git = Path.Combine(RepoRoot, ".git");
                var head = File.ReadAllText(Path.Combine(git, "HEAD")).Trim();
                if (!head.StartsWith("ref: ")) return head;
                var reference = head.Substring(5);
                var loose = Path.Combine(git, reference);
                if (File.Exists(loose)) return File.ReadAllText(loose).Trim();
                foreach (var line in File.ReadAllLines(Path.Combine(git, "packed-refs")))
                    if (line.EndsWith(" " + reference)) return line.Split(' ')[0];
            }
            catch (IOException) { }
            return "unknown";
        }
    }
}
