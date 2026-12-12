using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// Spawns a small seeded stage crowd. As in a real audience, most people dance in place facing
    /// the stage (+z), some stand, and only a few walk, along a band behind the crowd.
    /// Same seed, same crowd.
    /// </summary>
    public class CrowdSpawner : MonoBehaviour
    {
        public int Seed = 1;
        public int Count = 30;
        [Range(0f, 1f)] public float DancingShare = 0.7f;
        [Range(0f, 1f)] public float IdleShare = 0.2f;  // the rest walk
        public GameObject[] Avatars;                    // Rocketbox FBX models; "Female*" use the f controller
        public RuntimeAnimatorController MaleController, FemaleController;
        [Tooltip("Where the audience stands in front of the barrier: Unity x (x) and z (y), metres.")]
        public Rect CrowdArea = new Rect(-14f, 16f, 28f, 17f);
        [Tooltip("Band behind the crowd where the few walkers move: Unity x (x) and z (y), metres.")]
        public Rect WalkArea = new Rect(-22f, 2f, 44f, 12f);
        public float MinSpacing = 0.6f;
        [Tooltip("How far (degrees) standing and dancing people turn away from the stage.")]
        public float FacingSpreadDeg = 30f;

        readonly List<PersonAgent> _people = new List<PersonAgent>();
        public IReadOnlyList<PersonAgent> People => _people;

        void Awake()
        {
            var rng = new System.Random(Seed);
            int dancing = Mathf.RoundToInt(Count * DancingShare);
            int idle = Mathf.RoundToInt(Count * IdleShare);
            var placed = new List<Vector3>();
            for (int i = 0; i < Count; i++)
            {
                var activity = i < dancing ? PersonActivity.Dancing
                             : i < dancing + idle ? PersonActivity.Idle
                             : PersonActivity.Walking;
                bool walking = activity == PersonActivity.Walking;
                var pos = FreeSpot(rng, walking ? WalkArea : CrowdArea, placed);
                placed.Add(pos);
                float yaw = walking ? 360f * (float)rng.NextDouble()
                                    : FacingSpreadDeg * (2f * (float)rng.NextDouble() - 1f);

                var model = Avatars[rng.Next(Avatars.Length)];
                var go = Instantiate(model, pos, Quaternion.Euler(0f, yaw, 0f), transform);  // Awake sees the bind pose
                go.name = $"person_{i + 1:D3}_{model.name}";
                var animator = go.GetComponent<Animator>();
                animator.runtimeAnimatorController = model.name.StartsWith("Female") ? FemaleController : MaleController;

                var agent = go.AddComponent<PersonAgent>();
                agent.Pid = i + 1;
                agent.Activity = activity;
                agent.Seed = rng.Next();
                agent.WalkArea = WalkArea;
                _people.Add(agent);
            }
        }

        Vector3 FreeSpot(System.Random rng, Rect area, List<Vector3> taken)
        {
            for (int attempt = 0; attempt < 200; attempt++)
            {
                var p = new Vector3(area.xMin + (float)rng.NextDouble() * area.width, 0f,
                                    area.yMin + (float)rng.NextDouble() * area.height);
                bool free = true;
                foreach (var q in taken) if ((p - q).sqrMagnitude < MinSpacing * MinSpacing) { free = false; break; }
                if (free) return p;
            }
            return new Vector3(area.center.x, 0f, area.center.y);
        }
    }
}
