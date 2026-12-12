using FestPulse.Sim.Data;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    public enum PersonActivity { Walking, Idle, Dancing }

    /// <summary>
    /// One simulated person: plays the clip its activity asks for, steers while walking (the walk
    /// clip's root motion moves it forward), and samples itself as a PersonSnapshot for labelling.
    /// Its posture and activity labels come from what the simulator told it to do, not from its bones.
    /// </summary>
    [RequireComponent(typeof(Animator))]
    public class PersonAgent : MonoBehaviour
    {
        public int Pid;
        public PersonActivity Activity;
        public int Seed;
        [Tooltip("Walk targets are drawn from this rectangle of x (x) and z (y), local to Frame.")]
        public Rect WalkArea = new Rect(-20f, 0f, 40f, 30f);
        public Transform Frame;  // null: world
        public float TurnSpeedDeg = 120f;

        // Face points relative to the Head bone, in the character's frame (facing +z, +x = its
        // right, metres). Measured on Rocketbox Male_Adult_01 (head bone 1.59 m, crown 1.82 m).
        static readonly Vector3 HeadCenter = new Vector3(0f, 0.11f, 0.01f);
        static readonly HeadOffsets Face = new HeadOffsets(
            nose: new Vector3(0f, 0.06f, 0.13f),
            leftEye: new Vector3(-0.032f, 0.10f, 0.10f), rightEye: new Vector3(0.032f, 0.10f, 0.10f),
            leftEar: new Vector3(-0.075f, 0.085f, -0.01f), rightEar: new Vector3(0.075f, 0.085f, -0.01f));

        Animator _animator;
        Transform _head, _hips;
        SkinnedMeshRenderer _skin;
        Mesh _baked;
        System.Random _rng;
        Vector3 _target;
        HeadOffsets _faceLocal;     // Face, converted to the Head bone's own axes
        Vector3 _headCenterLocal;

        public Collider Body { get; private set; }

        void Awake()
        {
            _animator = GetComponent<Animator>();
            _head = _animator.GetBoneTransform(HumanBodyBones.Head);
            _hips = _animator.GetBoneTransform(HumanBodyBones.Hips);
            _skin = GetComponentInChildren<SkinnedMeshRenderer>();
            _baked = new Mesh();

            // Still in the bind pose here: express the character-frame offsets in head-bone axes once,
            // so they turn with the head afterwards (Rocketbox Biped bones have twisted axes).
            var toHead = Quaternion.Inverse(_head.rotation) * transform.rotation;
            _headCenterLocal = toHead * HeadCenter;
            _faceLocal = new HeadOffsets(toHead * Face.Nose, toHead * Face.LeftEye, toHead * Face.RightEye,
                                         toHead * Face.LeftEar, toHead * Face.RightEar);

            var capsule = gameObject.AddComponent<CapsuleCollider>();
            capsule.center = new Vector3(0f, 0.9f, 0f); capsule.height = 1.8f; capsule.radius = 0.25f;
            Body = capsule;
        }

        void Start()
        {
            _rng = new System.Random(Seed);
            string state = Activity switch
            {
                PersonActivity.Walking => _rng.Next(2) == 0 ? "walk_a" : "walk_b",
                PersonActivity.Dancing => _rng.Next(2) == 0 ? "dance_a" : "dance_b",
                _ => _rng.Next(2) == 0 ? "idle_a" : "idle_b",
            };
            _animator.applyRootMotion = Activity == PersonActivity.Walking;
            _animator.Play(state, 0, (float)_rng.NextDouble());  // random phase: no lock-step crowd
            if (Activity == PersonActivity.Walking) PickTarget();
        }

        void Update()
        {
            if (Activity != PersonActivity.Walking) return;
            var to = _target - transform.position; to.y = 0f;
            if (to.magnitude < 1.5f) { PickTarget(); return; }
            var want = Quaternion.LookRotation(to, Vector3.up);
            transform.rotation = Quaternion.RotateTowards(transform.rotation, want, TurnSpeedDeg * Time.deltaTime);
        }

        void PickTarget()
        {
            var p = new Vector3(WalkArea.xMin + (float)_rng.NextDouble() * WalkArea.width, 0f,
                                WalkArea.yMin + (float)_rng.NextDouble() * WalkArea.height);
            _target = Frame != null ? Frame.TransformPoint(p) : p;
        }

        /// <summary>This person right now, in Unity world space.</summary>
        public PersonSnapshot Snapshot()
        {
            var keypoints = CocoSkeleton.Keypoints(b => _animator.GetBoneTransform(b).position,
                                                   _head.position, _head.rotation, _faceLocal);
            _skin.BakeMesh(_baked, true);  // posed vertices in the renderer's space, scale applied
            var toWorld = Matrix4x4.TRS(_skin.transform.position, _skin.transform.rotation, Vector3.one);
            var local = _baked.vertices;
            var world = new Vector3[local.Length];
            for (int i = 0; i < local.Length; i++) world[i] = toWorld.MultiplyPoint3x4(local[i]);

            return new PersonSnapshot(Pid, keypoints, pelvis: _hips.position,
                                      headCenter: _head.position + _head.rotation * _headCenterLocal,
                                      vertices: world, posture: "upright", activity: ActivityLabel);
        }

        string ActivityLabel => Activity switch
        {
            PersonActivity.Walking => "walking",
            PersonActivity.Dancing => "dancing",
            _ => "idle",
        };
    }
}
