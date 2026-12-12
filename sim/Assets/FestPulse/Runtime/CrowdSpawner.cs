using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// Spawns a small seeded stage crowd. As in a real audience, most people dance in place facing
    /// the stage (+z), some stand, and only a few walk, along a band behind the crowd.
    /// All rectangles are in this object's local x/z, so it can be turned toward any stage.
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
        [Tooltip("If not empty, used instead of CrowdArea, filled in proportion to their size.")]
        public Rect[] CrowdAreas = new Rect[0];
        [Tooltip("Turn people toward Focus (local x/z) instead of straight along +z.")]
        public bool FaceFocus;
        public Vector2 Focus;
        public float MinSpacing = 0.6f;
        [Tooltip("How far (degrees) standing and dancing people turn away from the stage.")]
        public float FacingSpreadDeg = 30f;

        [Header("Back of the crowd")]
        [Tooltip("More people where no camera of the demo looks, for a full-looking festival. They do not change where anyone else stands.")]
        public int BackCount;
        public Rect BackArea;

        [Header("Scripted fall (FallScenario)")]
        public bool HasFaller;
        [Tooltip("The one who will fall: an index into Avatars, where they stand (local x/z) and face.")]
        public int FallerAvatar;
        public Vector2 FallerStand;
        public float FallerYawDeg;
        [Tooltip("Nobody is spawned here, so the fallen body stays visible: the body's centre, the direction to the fixed camera (local x/z) and the clear distances around it.")]
        public Vector2 ClearCentre;
        public Vector2 ClearToViewer;
        public float ClearHalfWidth = 2f, ClearBehind = 1.2f, ClearFront = 3.5f;

        [Header("Scripted moshpit (Moshpit)")]
        [Tooltip("How many people can start a pit; 0: none. They dance on a ring until then.")]
        public int MosherCount;
        [Tooltip("Centre of the pit, local x/z. Nobody else is spawned within PitRadius + 1.5 m.")]
        public Vector2 PitCentre;
        public float PitRadius = 3.5f;

        public readonly List<PersonAgent> Moshers = new List<PersonAgent>();
        public Vector3 PitCentreWorld => transform.TransformPoint(new Vector3(PitCentre.x, 0f, PitCentre.y));

        [Header("Scripted fight (Fight)")]
        [Tooltip("How many people can start a fight; 0: none. They stand on a small ring until then.")]
        public int FighterCount;
        [Tooltip("Where they fight, local x/z. Nobody else is spawned within FightClearM.")]
        public Vector2 FightCentre;
        public float FightRadius = 1f, FightClearM = 6.5f;

        public readonly List<PersonAgent> Fighters = new List<PersonAgent>();
        public Vector3 FightCentreWorld => transform.TransformPoint(new Vector3(FightCentre.x, 0f, FightCentre.y));

        readonly List<PersonAgent> _people = new List<PersonAgent>();
        public IReadOnlyList<PersonAgent> People => _people;
        public PersonAgent Faller { get; private set; }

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
                var pos = FreeSpot(rng, walking ? WalkArea : PickCrowdArea(rng), placed);
                placed.Add(pos);
                float toStage = FaceFocus ? Mathf.Atan2(Focus.x - pos.x, Focus.y - pos.z) * Mathf.Rad2Deg : 0f;
                float yaw = walking ? 360f * (float)rng.NextDouble()
                                    : toStage + FacingSpreadDeg * (2f * (float)rng.NextDouble() - 1f);

                Spawn(Avatars[rng.Next(Avatars.Length)], i + 1, activity, pos, yaw, rng.Next());
            }
            if (HasFaller)
            {
                Faller = Spawn(Avatars[FallerAvatar], Count + 1, PersonActivity.Dancing,
                               new Vector3(FallerStand.x, 0f, FallerStand.y), FallerYawDeg, Seed);
                Faller.Precise = true;
            }
            for (int i = 0; i < MosherCount; i++)
            {
                float angle = 2f * Mathf.PI * i / MosherCount;
                var pos = new Vector3(PitCentre.x + PitRadius * Mathf.Cos(angle), 0f, PitCentre.y + PitRadius * Mathf.Sin(angle));
                float yaw = Mathf.Atan2(PitCentre.x - pos.x, PitCentre.y - pos.z) * Mathf.Rad2Deg;
                Moshers.Add(Spawn(Avatars[rng.Next(Avatars.Length)], _people.Count + 1, PersonActivity.Dancing, pos, yaw, rng.Next()));
            }
            for (int i = 0; i < FighterCount; i++)
            {
                float angle = 2f * Mathf.PI * i / FighterCount;
                var pos = new Vector3(FightCentre.x + FightRadius * Mathf.Cos(angle), 0f, FightCentre.y + FightRadius * Mathf.Sin(angle));
                float yaw = Mathf.Atan2(FightCentre.x - pos.x, FightCentre.y - pos.z) * Mathf.Rad2Deg;
                var fighter = Spawn(Avatars[rng.Next(Avatars.Length)], _people.Count + 1, PersonActivity.Idle, pos, yaw, rng.Next());
                Fighters.Add(fighter);
            }
            var back = new System.Random(Seed + 1);
            for (int i = 0; i < BackCount; i++)
            {
                var activity = back.NextDouble() < 0.7 ? PersonActivity.Dancing : PersonActivity.Idle;
                var pos = FreeSpot(back, BackArea, placed);
                placed.Add(pos);
                float yaw = Mathf.Atan2(Focus.x - pos.x, Focus.y - pos.z) * Mathf.Rad2Deg
                            + FacingSpreadDeg * (2f * (float)back.NextDouble() - 1f);
                Spawn(Avatars[back.Next(Avatars.Length)], _people.Count + 1, activity, pos, yaw, back.Next());
            }
        }

        PersonAgent Spawn(GameObject model, int pid, PersonActivity activity, Vector3 pos, float yaw, int seed)
        {
            var go = Instantiate(model, transform.TransformPoint(pos),  // Awake sees the bind pose
                                 transform.rotation * Quaternion.Euler(0f, yaw, 0f), transform);
            go.name = $"person_{pid:D3}_{model.name}";
            var animator = go.GetComponent<Animator>();
            animator.runtimeAnimatorController = model.name.StartsWith("Female") ? FemaleController : MaleController;

            var agent = go.AddComponent<PersonAgent>();
            agent.Pid = pid;
            agent.Activity = activity;
            agent.Seed = seed;
            agent.WalkArea = WalkArea;
            agent.Frame = transform;
            _people.Add(agent);
            return agent;
        }

        bool Cleared(Vector3 p)
        {
            if (MosherCount > 0 && (new Vector2(p.x, p.z) - PitCentre).magnitude < PitRadius + 1.5f) return true;
            if (FighterCount > 0 && (new Vector2(p.x, p.z) - FightCentre).magnitude < FightClearM) return true;
            if (!HasFaller) return false;
            var d = new Vector2(p.x, p.z) - ClearCentre;
            float toViewer = Vector2.Dot(d, ClearToViewer);
            float across = Vector2.Dot(d, new Vector2(-ClearToViewer.y, ClearToViewer.x));
            return Mathf.Abs(across) < ClearHalfWidth && toViewer > -ClearBehind && toViewer < ClearFront;
        }

        Rect PickCrowdArea(System.Random rng)
        {
            if (CrowdAreas.Length == 0) return CrowdArea;
            float total = 0f;
            foreach (var a in CrowdAreas) total += a.width * a.height;
            float pick = (float)rng.NextDouble() * total;
            foreach (var a in CrowdAreas) if ((pick -= a.width * a.height) <= 0f) return a;
            return CrowdAreas[CrowdAreas.Length - 1];
        }

        Vector3 FreeSpot(System.Random rng, Rect area, List<Vector3> taken)
        {
            for (int attempt = 0; attempt < 200; attempt++)
            {
                var p = new Vector3(area.xMin + (float)rng.NextDouble() * area.width, 0f,
                                    area.yMin + (float)rng.NextDouble() * area.height);
                bool free = !Cleared(p);
                if (free) foreach (var q in taken) if ((p - q).sqrMagnitude < MinSpacing * MinSpacing) { free = false; break; }
                if (free) return p;
            }
            return new Vector3(area.center.x, 0f, area.center.y);
        }
    }
}
