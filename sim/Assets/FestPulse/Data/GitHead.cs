using System.IO;

namespace FestPulse.Sim.Data
{
    public static class GitHead
    {
        /// <summary>Commit id of the checked-out branch, read from .git without running git.</summary>
        public static string Read(string repoRoot)
        {
            try
            {
                var git = Path.Combine(repoRoot, ".git");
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
