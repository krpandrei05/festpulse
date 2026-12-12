using FestPulse.Sim.Data;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    public enum PersonActivity { Walking, Idle, Dancing, Fallen, Moshing, Fighting }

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
        [Tooltip("Label this person from the skinned mesh even in a live recording.")]
        public bool Precise;

        /// <summary>The fall clip's backward fall has put the body on the ground by then.</summary>
        public const float LandedAfterS = 1.5f;

        /// <summary>Time.time of the fall, or -1 while standing.</summary>
        public float FellAt { get; private set; } = -1f;
        public Vector3 Pelvis => _hips.position;
        bool _lying;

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

        /// <summary>Scripted fall (controller state "fall"); the person then stays where they lie.</summary>
        public void Fall()
        {
            if (FellAt >= 0f) return;
            FellAt = Time.time;
            Activity = PersonActivity.Fallen;
            _animator.applyRootMotion = false;
            _animator.CrossFadeInFixedTime("fall", 0.2f, 0, 0f);
        }

        /// <summary>The walk clip's own pace, to play it faster for someone running (Moshpit).</summary>
        const float WalkClipMps = 1.3f;

        /// <summary>Starts or ends running in the moshpit; Moshpit moves the person.</summary>
        public void Mosh(bool on, float speed)
        {
            Activity = on ? PersonActivity.Moshing : PersonActivity.Dancing;
            _animator.speed = on ? speed / WalkClipMps : 1f;
            _animator.CrossFadeInFixedTime(on ? "walk_a" : "dance_a", 0.2f);
        }

        /// <summary>Starts or ends punching; Fight moves the person.</summary>
        public void SetFighting(bool on)
        {
            Activity = on ? PersonActivity.Fighting : PersonActivity.Idle;
            _animator.CrossFadeInFixedTime(on ? "punch" : "idle_a", 0.2f);
        }

        /// <summary>Lays the occlusion capsule along the fallen body.</summary>
        void LieDown()
        {
            _lying = true;
            var head = transform.InverseTransformPoint(_head.position);
            var hips = transform.InverseTransformPoint(_hips.position);
            var capsule = (CapsuleCollider)Body;
            capsule.direction = Mathf.Abs(head.x - hips.x) > Mathf.Abs(head.z - hips.z) ? 0 : 2;
            capsule.center = new Vector3(hips.x, 0.2f, hips.z);
            capsule.radius = 0.2f;
        }

        void Update()
        {
            if (!_lying && FellAt >= 0f && Time.time - FellAt >= LandedAfterS) LieDown();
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
        /// <param name="precise">false: the box comes from padded keypoints, not the skinned mesh
        /// (baking a whole crowd every label frame is too slow while playing).</param>
        public PersonSnapshot Snapshot(bool precise = true)
        {
            var keypoints = CocoSkeleton.Keypoints(b => _animator.GetBoneTransform(b).position,
                                                   _head.position, _head.rotation, _faceLocal);
            var world = precise ? MeshVertices() : Padded(keypoints);

            return new PersonSnapshot(Pid, keypoints, pelvis: _hips.position,
                                      headCenter: _head.position + _head.rotation * _headCenterLocal,
                                      vertices: world,
                                      posture: FellAt >= 0f && Time.time - FellAt >= LandedAfterS ? "down" : "upright",
                                      activity: ActivityLabel);
        }

        Vector3[] MeshVertices()
        {
            _skin.BakeMesh(_baked, true);  // posed vertices in the renderer's space, scale applied
            var toWorld = Matrix4x4.TRS(_skin.transform.position, _skin.transform.rotation, Vector3.one);
            var local = _baked.vertices;
            var world = new Vector3[local.Length];
            for (int i = 0; i < local.Length; i++) world[i] = toWorld.MultiplyPoint3x4(local[i]);
            return world;
        }

        static readonly Vector3[] Padding =
        {
            new Vector3(0.12f, 0f, 0f), new Vector3(-0.12f, 0f, 0f), new Vector3(0f, 0.12f, 0f),
            new Vector3(0f, -0.08f, 0f), new Vector3(0f, 0f, 0.12f), new Vector3(0f, 0f, -0.12f),
        };

        static Vector3[] Padded(Vector3[] points)
        {
            var result = new Vector3[points.Length * Padding.Length];
            for (int i = 0; i < points.Length; i++)
                for (int j = 0; j < Padding.Length; j++) result[i * Padding.Length + j] = points[i] + Padding[j];
            return result;
        }

        string ActivityLabel => Activity switch
        {
            PersonActivity.Walking => "walking",
            PersonActivity.Dancing => "dancing",
            PersonActivity.Fallen => "fallen",
            PersonActivity.Moshing => "moshing",
            PersonActivity.Fighting => "fighting",
            _ => "idle",
        };
    }
}
