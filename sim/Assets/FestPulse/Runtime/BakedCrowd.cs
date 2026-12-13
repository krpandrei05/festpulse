using System.Collections.Generic;
using FestPulse.Sim.Data;
using UnityEngine;
using UnityEngine.Rendering;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// A dense crowd without one Animator per person. Each avatar's dance and idle clips are baked
    /// into short flipbooks (posed meshes, COCO keypoints and a box outline per frame), people are
    /// placed by the floor space their pose really takes so nobody overlaps, and everyone is drawn
    /// with GPU instancing. Labels come from the baked keypoints, so a baked person is labelled
    /// like a PersonAgent. Only the main stage's Golden Circle and general area are filled.
    /// </summary>
    public class BakedCrowd : MonoBehaviour
    {
        public GameObject[] Avatars;
        public RuntimeAnimatorController MaleController, FemaleController;
        [Tooltip("Baked clips: their controller states; idle ones are the compact poses of the front rows.")]
        public string[] States = { "dance_a", "dance_b", "idle_a" };
        public int FramesPerClip = 16;
        public float BakeFps = 8f;
        [Tooltip("Beyond this distance from every viewing camera a person is drawn simplified and still.")]
        public float NearM = 150f;
        public int FirstPid = 10001;
        [Tooltip("Cameras whose view decides who is drawn and how; empty: Camera.main.")]
        public List<Camera> ViewCameras = new List<Camera>();

        const float Cell = 0.05f;        // floor grid for footprints, metres
        const float BodyRadius = 0.22f;  // occlusion cylinder
        const float BodyHeight = 1.75f;

        sealed class Clip
        {
            public int Avatar;
            public string State;
            public bool Idle;
            public Mesh[] Frames;            // posed, full detail
            public Mesh Far;                 // first frame, lowest LOD level
            public Matrix4x4 Offset;         // renderer pose relative to the person's root
            public Vector3[][] Keypoints;    // per frame, 17, root space
            public Vector3[] Pelvis, Head;   // per frame, root space
            public Vector3[][] Outline;      // per frame, a subsample of the posed vertices, root space
            public Vector2Int[] Footprint;   // floor cells any frame touches, root space
        }

        readonly List<Clip> _clips = new List<Clip>();
        Material[][] _materials;  // per avatar, instancing copies

        // People, one entry each.
        readonly List<Vector3> _pos = new List<Vector3>();
        readonly List<float> _yaw = new List<float>();
        readonly List<int> _clip = new List<int>();
        readonly List<float> _phase = new List<float>();
        readonly List<bool> _alive = new List<bool>();
        Matrix4x4[] _root;  // person root to world
        readonly Dictionary<Vector2Int, List<int>> _bodyGrid = new Dictionary<Vector2Int, List<int>>();

        List<Matrix4x4>[][] _near;  // [clip][frame]
        List<Matrix4x4>[] _far;     // [clip]

        public int Count => _pos.Count;
        public bool Baked => _clips.Count > 0;

        // ---------------------------------------------------------------- baking

        /// <summary>Bakes every avatar's clips. Call once, in play mode.</summary>
        public void Bake()
        {
            _materials = new Material[Avatars.Length][];
            for (int a = 0; a < Avatars.Length; a++)
            {
                var source = Avatars[a].GetComponentInChildren<SkinnedMeshRenderer>().sharedMaterials;
                _materials[a] = new Material[source.Length];
                for (int i = 0; i < source.Length; i++) _materials[a][i] = new Material(source[i]) { enableInstancing = true };
                foreach (var state in States) _clips.Add(BakeClip(a, state));
            }
            _near = new List<Matrix4x4>[_clips.Count][];
            _far = new List<Matrix4x4>[_clips.Count];
            for (int c = 0; c < _clips.Count; c++)
            {
                _near[c] = new List<Matrix4x4>[FramesPerClip];
                for (int f = 0; f < FramesPerClip; f++) _near[c][f] = new List<Matrix4x4>();
                _far[c] = new List<Matrix4x4>();
            }
            Debug.Log($"[BakedCrowd] baked {_clips.Count} clips x {FramesPerClip} frames");
        }

        Clip BakeClip(int avatar, string state)
        {
            var model = Avatars[avatar];
            var origin = new Vector3(0f, -500f, 0f);
            var go = Instantiate(model, origin, Quaternion.identity);  // bind pose until the Animator runs
            var animator = go.GetComponent<Animator>();
            animator.runtimeAnimatorController = model.name.StartsWith("Female") ? FemaleController : MaleController;
            animator.applyRootMotion = false;
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            var agent = go.AddComponent<PersonAgent>();  // its Awake reads the bind pose for the face points
            var skin = go.GetComponentInChildren<SkinnedMeshRenderer>();

            var clip = new Clip
            {
                Avatar = avatar, State = state, Idle = state.StartsWith("idle"),
                Frames = new Mesh[FramesPerClip], Keypoints = new Vector3[FramesPerClip][],
                Pelvis = new Vector3[FramesPerClip], Head = new Vector3[FramesPerClip],
                Outline = new Vector3[FramesPerClip][],
            };
            var cells = new HashSet<Vector2Int>();
            var toRoot = go.transform.worldToLocalMatrix;
            animator.Play(state, 0, 0f);
            animator.Update(0f);
            float start = 0.13f;  // into the clip, past any lead-in
            for (int f = 0; f < FramesPerClip; f++)
            {
                var info = animator.GetCurrentAnimatorStateInfo(0);
                float length = Mathf.Max(info.length, 0.1f);
                animator.Play(state, 0, (start * length + f / BakeFps) / length % 1f);
                animator.Update(0f);

                var mesh = new Mesh { name = $"{model.name}_{state}_{f}" };
                skin.BakeMesh(mesh, true);
                mesh.RecalculateBounds();
                clip.Frames[f] = mesh;
                if (f == 0) clip.Offset = toRoot * Matrix4x4.TRS(skin.transform.position, skin.transform.rotation, Vector3.one);

                var snap = agent.Snapshot(precise: true);
                clip.Keypoints[f] = new Vector3[17];
                for (int k = 0; k < 17; k++) clip.Keypoints[f][k] = toRoot.MultiplyPoint3x4(snap.Keypoints[k]);
                clip.Pelvis[f] = toRoot.MultiplyPoint3x4(snap.Pelvis);
                clip.Head[f] = toRoot.MultiplyPoint3x4(snap.HeadCenter);
                var outline = new List<Vector3>();
                for (int v = 0; v < snap.Vertices.Count; v++)
                {
                    var p = toRoot.MultiplyPoint3x4(snap.Vertices[v]);
                    if (v % 40 == 0) outline.Add(p);
                    if (p.y > 0.05f) cells.Add(new Vector2Int(Mathf.FloorToInt(p.x / Cell), Mathf.FloorToInt(p.z / Cell)));
                }
                // The extremes matter for the box: keep the highest, lowest and outermost points too.
                outline.AddRange(Extremes(snap.Vertices, toRoot));
                clip.Outline[f] = outline.ToArray();
            }
            // Exact cells, no margin: neighbours may touch (as in a packed crowd) but never interpenetrate.
            clip.Footprint = new Vector2Int[cells.Count];
            cells.CopyTo(clip.Footprint);

#if UNITY_EDITOR
            var far = Object.Instantiate(clip.Frames[0]);
            UnityEditor.MeshLodUtility.GenerateMeshLods(far, 5);
            clip.Far = LodMesh(far, far.lodCount - 1);
            Destroy(far);
#else
            clip.Far = clip.Frames[0];
#endif
            Destroy(go);
            return clip;
        }

        static IEnumerable<Vector3> Extremes(IReadOnlyList<Vector3> vertices, Matrix4x4 toRoot)
        {
            Vector3 minX = Vector3.positiveInfinity, maxX = Vector3.negativeInfinity, minY = minX, maxY = maxX, minZ = minX, maxZ = maxX;
            for (int i = 0; i < vertices.Count; i++)
            {
                var p = toRoot.MultiplyPoint3x4(vertices[i]);
                if (p.x < minX.x) minX = p; if (p.x > maxX.x) maxX = p;
                if (p.y < minY.y) minY = p; if (p.y > maxY.y) maxY = p;
                if (p.z < minZ.z) minZ = p; if (p.z > maxZ.z) maxZ = p;
            }
            return new[] { minX, maxX, minY, maxY, minZ, maxZ };
        }

        /// <summary>A copy of the mesh with only one LOD level's triangles in each submesh
        /// (a mesh with LODs draws every level at once when drawn instanced).</summary>
        static Mesh LodMesh(Mesh src, int lod)
        {
            var m = new Mesh { name = src.name + "_lod" + lod, indexFormat = src.indexFormat };
            m.vertices = src.vertices; m.normals = src.normals; m.tangents = src.tangents; m.uv = src.uv;
            m.subMeshCount = src.subMeshCount;
            using (var data = Mesh.AcquireReadOnlyMeshData(src))
            {
                bool short16 = src.indexFormat == IndexFormat.UInt16;
                var i16 = short16 ? data[0].GetIndexData<ushort>() : default;
                var i32 = short16 ? default : data[0].GetIndexData<uint>();
                for (int s = 0; s < src.subMeshCount; s++)
                {
                    var desc = src.GetSubMesh(s);
                    int start = 0, count = desc.indexCount;
                    if (lod < src.lodCount) { var r = src.GetLod(s, lod); start = (int)r.indexStart; count = (int)r.indexCount; }
                    var tri = new int[count];
                    for (int i = 0; i < count; i++)
                    {
                        int at = desc.indexStart + start + i;
                        tri[i] = desc.baseVertex + (short16 ? i16[at] : (int)i32[at]);
                    }
                    m.SetTriangles(tri, s, false);
                }
            }
            m.RecalculateBounds();
            return m;
        }

        // ---------------------------------------------------------------- placement

        // Site geometry of the main stage (config/site.yaml), site frame = Unity x/z.
        static readonly Vector2[] Golden = V(167.1f, 262.0f, 252.7f, 234.2f, 266.9f, 277.9f, 181.3f, 305.7f);
        static readonly Vector2[] General = V(186.0f, 304.2f, 295.4f, 268.6f, 337.1f, 397.0f, 227.8f, 432.6f);
        static readonly Vector2[] FrontBarrier = V(168.0f, 264.8f, 206.0f, 252.5f, 215.6f, 282.0f, 218.2f, 285.3f, 222.1f, 285.6f,
                                                   225.0f, 283.1f, 225.1f, 278.9f, 215.6f, 249.4f, 253.6f, 237.0f);
        static readonly Vector2[][] Obstacles =
        {
            // The security pit and catwalk: the front barrier closed along the Golden Circle's stage edge.
            V(168.0f, 264.8f, 206.0f, 252.5f, 215.6f, 282.0f, 218.2f, 285.3f, 222.1f, 285.6f, 225.0f, 283.1f,
              225.1f, 278.9f, 215.6f, 249.4f, 253.6f, 237.0f, 252.7f, 234.2f, 167.1f, 262.0f),
            V(221.2f, 302.2f, 232.6f, 298.5f, 236.3f, 309.9f, 224.9f, 313.6f),  // front of house (restricted area foh-main)
        };
        // Barriers, trusses and towers not listed above are found with the physics scene (Blocked).

        public static bool InGolden(Vector3 unity) => Inside(Golden, new Vector2(unity.x, unity.z));

        static bool Inside(Vector2[] poly, Vector2 p)
        {
            bool c = false;
            for (int i = 0, j = poly.Length - 1; i < poly.Length; j = i++)
                if ((poly[i].y > p.y) != (poly[j].y > p.y) &&
                    p.x < (poly[j].x - poly[i].x) * (p.y - poly[i].y) / (poly[j].y - poly[i].y) + poly[i].x) c = !c;
            return c;
        }
        static readonly Vector2 StageFocus = new Vector2(204f, 236f);
        static readonly Vector2 FrontOfHouse = new Vector2(228.7f, 306.1f);

        static Vector2[] V(params float[] xy)
        {
            var v = new Vector2[xy.Length / 2];
            for (int i = 0; i < v.Length; i++) v[i] = new Vector2(xy[2 * i], xy[2 * i + 1]);
            return v;
        }

        /// <summary>
        /// People per m2 at a distance from the front barrier: packed and mostly standing at the
        /// front, dancing with room behind, thinning toward the back of the general area.
        /// </summary>
        public static float TargetDensity(float fromBarrierM, bool golden)
        {
            if (fromBarrierM < 8f) return 4.2f;
            if (fromBarrierM < 25f) return 3.2f;
            if (golden) return 2.6f;
            return Mathf.Lerp(2.4f, 1.0f, Mathf.InverseLerp(45f, 170f, fromBarrierM));
        }

        /// <summary>Share of standing (compact) people at a distance from the front barrier.</summary>
        static float IdleShare(float fromBarrierM) => fromBarrierM < 8f ? 0.85f : fromBarrierM < 25f ? 0.45f : 0.25f;

        /// <summary>
        /// Fills the main stage crowd again. densityScale multiplies TargetDensity (episodes vary it);
        /// same seed, same crowd. Nobody is placed where `keepClear` returns true.
        /// </summary>
        public void Place(int seed, float densityScale, System.Func<Vector2, bool> keepClear = null)
        {
            var rng = new System.Random(seed);
            _pos.Clear(); _yaw.Clear(); _clip.Clear(); _phase.Clear(); _alive.Clear(); _bodyGrid.Clear();
            var taken = new HashSet<Vector2Int>();
            var idleClips = new List<int>(); var danceClips = new List<int>();
            for (int c = 0; c < _clips.Count; c++) (_clips[c].Idle ? idleClips : danceClips).Add(c);

            // Loose rows facing the stage, as people stand at a concert: v runs from the stage to the
            // back, u across. Spacing follows the local target density; every point tries a few poses
            // and turns and keeps the first that touches nobody.
            var forward = (StageFocus - FrontOfHouse).normalized;   // toward the stage
            var across = new Vector2(forward.y, -forward.x);
            var all = new List<Vector2>(Golden); all.AddRange(General);
            float uMin = float.MaxValue, uMax = float.MinValue, vMin = float.MaxValue, vMax = float.MinValue;
            foreach (var q in all)
            {
                float u = Vector2.Dot(q, across), v = -Vector2.Dot(q, forward);
                uMin = Mathf.Min(uMin, u); uMax = Mathf.Max(uMax, u); vMin = Mathf.Min(vMin, v); vMax = Mathf.Max(vMax, v);
            }
            int row = 0;
            for (float v = vMin; v < vMax; row++)
            {
                // Density of this row, probed at its middle (rows are nearly parallel to the barrier).
                var mid = across * ((uMin + uMax) / 2) - forward * v;
                float rowDensity = Mathf.Max(0.3f, TargetDensity(Distance(FrontBarrier, mid), Inside(Golden, mid)) * densityScale);
                float colGap = Mathf.Sqrt(1f / rowDensity) * 1.15f, rowGap = 1f / (rowDensity * colGap);
                for (float u = uMin + (row % 2) * colGap / 2; u < uMax; u += colGap)
                {
                    for (int attempt = 0; attempt < 6; attempt++)
                    {
                        float ju = (float)(rng.NextDouble() * 2 - 1) * 0.3f * colGap, jv = (float)(rng.NextDouble() * 2 - 1) * 0.3f * rowGap;
                        var p = across * (u + ju) - forward * (v + jv);
                        bool golden = Inside(Golden, p);
                        if (!golden && !Inside(General, p)) break;
                        if (Blocked(p) || (keepClear != null && keepClear(p))) break;
                        float d = Distance(FrontBarrier, p);
                        // Later attempts lean to the compact standing poses.
                        bool idle = rng.NextDouble() < IdleShare(d) + attempt * 0.15f;
                        var pool = idle && idleClips.Count > 0 ? idleClips : danceClips;
                        int clip = pool[rng.Next(pool.Count)];
                        float yaw = Mathf.Atan2(StageFocus.x - p.x, StageFocus.y - p.y) * Mathf.Rad2Deg
                                    + (float)(rng.NextDouble() * 2 - 1) * (attempt < 3 ? 20f : 45f);
                        if (!Fits(_clips[clip].Footprint, p, yaw, taken, stamp: false)) continue;
                        Fits(_clips[clip].Footprint, p, yaw, taken, stamp: true);
                        Add(new Vector3(p.x, 0f, p.y), yaw, clip, (float)rng.NextDouble() * 2f * FramesPerClip);
                        break;
                    }
                }
                v += rowGap;
            }
            _root = new Matrix4x4[_pos.Count];
            for (int i = 0; i < _pos.Count; i++) _root[i] = Matrix4x4.TRS(_pos[i], Quaternion.Euler(0f, _yaw[i], 0f), Vector3.one);
            Debug.Log($"[BakedCrowd] placed {_pos.Count} people (seed {seed}, density x{densityScale:F2})");
        }

        void Add(Vector3 p, float yaw, int clip, float phase)
        {
            int i = _pos.Count;
            _pos.Add(p); _yaw.Add(yaw); _clip.Add(clip); _phase.Add(phase); _alive.Add(true);
            var key = new Vector2Int(Mathf.FloorToInt(p.x), Mathf.FloorToInt(p.z));
            if (!_bodyGrid.TryGetValue(key, out var list)) _bodyGrid[key] = list = new List<int>();
            list.Add(i);
        }

        static bool Blocked(Vector2 p)
        {
            foreach (var o in Obstacles) if (Inside(o, p)) return true;
            // Structures not in the site file (barrier posts, trusses): ask the physics scene.
            return Physics.CheckCapsule(new Vector3(p.x, 0.4f, p.y), new Vector3(p.x, 1.6f, p.y), 0.2f,
                                        Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
        }

        static bool Fits(Vector2Int[] footprint, Vector2 at, float yawDeg, HashSet<Vector2Int> taken, bool stamp)
        {
            float r = yawDeg * Mathf.Deg2Rad, cos = Mathf.Cos(r), sin = Mathf.Sin(r);
            foreach (var c in footprint)
            {
                float lx = (c.x + 0.5f) * Cell, lz = (c.y + 0.5f) * Cell;
                // Unity yaw turns +z toward +x: world = (x cos + z sin, -x sin + z cos).
                var cell = new Vector2Int(Mathf.FloorToInt((at.x + lx * cos + lz * sin) / Cell),
                                          Mathf.FloorToInt((at.y - lx * sin + lz * cos) / Cell));
                if (stamp) taken.Add(cell);
                else if (taken.Contains(cell)) return false;
            }
            return true;
        }

        static void Bounds2(Vector2[] poly, out Vector2 min, out Vector2 max)
        {
            min = new Vector2(float.MaxValue, float.MaxValue); max = new Vector2(float.MinValue, float.MinValue);
            foreach (var p in poly) { min = Vector2.Min(min, p); max = Vector2.Max(max, p); }
        }

        static float Distance(Vector2[] line, Vector2 p)
        {
            float best = float.MaxValue;
            for (int i = 0; i + 1 < line.Length; i++)
            {
                var a = line[i]; var ab = line[i + 1] - a;
                float t = Mathf.Clamp01(Vector2.Dot(p - a, ab) / ab.sqrMagnitude);
                best = Mathf.Min(best, Vector2.Distance(p, a + t * ab));
            }
            return best;
        }

        /// <summary>Removes everyone within radius of a point (room for a scripted person); returns how many.</summary>
        public int Clear(Vector3 centre, float radius)
        {
            int n = 0;
            for (int i = 0; i < _pos.Count; i++)
                if (_alive[i] && new Vector2(_pos[i].x - centre.x, _pos[i].z - centre.z).sqrMagnitude < radius * radius) { _alive[i] = false; n++; }
            return n;
        }

        readonly HashSet<int> _hidden = new HashSet<int>();

        /// <summary>Hides the people within radius of a point until ShowHidden (a pit opening).</summary>
        public void Hide(Vector3 centre, float radius)
        {
            for (int i = 0; i < _pos.Count; i++)
                if (_alive[i] && new Vector2(_pos[i].x - centre.x, _pos[i].z - centre.z).sqrMagnitude < radius * radius)
                { _alive[i] = false; _hidden.Add(i); }
        }

        /// <summary>Brings back the hidden people farther than radius from a point (a pit closing).</summary>
        public void ShowHidden(Vector3 centre, float radius)
        {
            _hidden.RemoveWhere(i =>
            {
                if (new Vector2(_pos[i].x - centre.x, _pos[i].z - centre.z).sqrMagnitude < radius * radius) return false;
                _alive[i] = true;
                return true;
            });
        }

        /// <summary>Whether the whole disc is crowd ground: inside the stage's areas, clear of barriers and structures.</summary>
        public static bool IsOpenGround(Vector3 centre, float radius)
        {
            var c = new Vector2(centre.x, centre.z);
            if (Distance(FrontBarrier, c) < radius + 0.5f) return false;
            for (float r = radius; r > 0f; r -= 1f)
                for (int i = 0; i < 24; i++)
                {
                    var p = c + new Vector2(Mathf.Cos(i * Mathf.PI / 12f), Mathf.Sin(i * Mathf.PI / 12f)) * r;
                    if ((!Inside(Golden, p) && !Inside(General, p)) || Blocked(p)) return false;
                }
            return true;
        }

        /// <summary>A baked person handed over to a scripted scene.</summary>
        public struct Taken
        {
            public int Pid, Avatar;
            public Vector3 Position;
            public float YawDeg;
            public bool Dancing;
        }

        /// <summary>Removes everyone within radius of a point and says who they were, so animated people can replace them.</summary>
        public List<Taken> Take(Vector3 centre, float radius)
        {
            var taken = new List<Taken>();
            for (int i = 0; i < _pos.Count; i++)
            {
                if (!_alive[i] || new Vector2(_pos[i].x - centre.x, _pos[i].z - centre.z).sqrMagnitude >= radius * radius) continue;
                var clip = _clips[_clip[i]];
                taken.Add(new Taken { Pid = FirstPid + i, Avatar = clip.Avatar, Position = _pos[i], YawDeg = _yaw[i], Dancing = !clip.Idle });
                _alive[i] = false;
            }
            return taken;
        }

        /// <summary>Position of a random person standing within `within` of a point, or null.</summary>
        public Vector3? RandomPersonNear(System.Random rng, Vector3 point, float within)
        {
            var near = new List<int>();
            for (int i = 0; i < _pos.Count; i++)
                if (_alive[i] && new Vector2(_pos[i].x - point.x, _pos[i].z - point.z).sqrMagnitude < within * within) near.Add(i);
            return near.Count == 0 ? (Vector3?)null : _pos[near[rng.Next(near.Count)]];
        }

        public Vector3 RandomPerson(System.Random rng) => _pos[rng.Next(_pos.Count)];

        // ---------------------------------------------------------------- playback and drawing

        int FrameAt(int i, float time)
        {
            // Ping-pong through the baked frames: no jump where the baked window ends.
            int period = 2 * FramesPerClip - 2;
            int k = Mathf.FloorToInt(time * BakeFps + _phase[i]) % period;
            return k < FramesPerClip ? k : period - k;
        }

        void Update()
        {
            if (_near == null || _root == null) return;
            var cams = ViewCameras.Count > 0 ? ViewCameras : (Camera.main != null ? new List<Camera> { Camera.main } : null);
            if (cams == null) return;
            var planes = new List<Plane[]>();
            foreach (var c in cams) if (c != null && (c.enabled || ViewCameras.Count > 0)) planes.Add(GeometryUtility.CalculateFrustumPlanes(c));

            foreach (var lists in _near) foreach (var l in lists) l.Clear();
            foreach (var l in _far) l.Clear();
            float time = Time.time;
            for (int i = 0; i < _pos.Count; i++)
            {
                if (!_alive[i]) continue;
                var centre = _pos[i] + Vector3.up;
                float nearest = float.MaxValue;
                for (int c = 0; c < planes.Count; c++)
                {
                    bool inside = true;
                    foreach (var pl in planes[c]) if (pl.GetDistanceToPoint(centre) < -1.5f) { inside = false; break; }
                    if (inside) nearest = Mathf.Min(nearest, Vector3.Distance(cams[c].transform.position, centre));
                }
                if (nearest == float.MaxValue) continue;
                var clip = _clips[_clip[i]];
                var m = _root[i] * clip.Offset;
                if (nearest < NearM) _near[_clip[i]][FrameAt(i, time)].Add(m);
                else _far[_clip[i]].Add(m);
            }
            for (int c = 0; c < _clips.Count; c++)
            {
                var clip = _clips[c];
                for (int f = 0; f < FramesPerClip; f++) Draw(_near[c][f], clip.Frames[f], _materials[clip.Avatar], clip.Frames[f].subMeshCount);
                Draw(_far[c], clip.Far, _materials[clip.Avatar], Mathf.Min(2, clip.Far.subMeshCount));  // no hair cards far away
            }
        }

        static void Draw(List<Matrix4x4> list, Mesh mesh, Material[] materials, int submeshes)
        {
            if (list.Count == 0) return;
            for (int s = 0; s < submeshes && s < materials.Length; s++)
            {
                var rp = new RenderParams(materials[s]) { shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false };
                for (int start = 0; start < list.Count; start += 1023)
                    Graphics.RenderMeshInstanced(rp, mesh, s, list, Mathf.Min(1023, list.Count - start), start);
            }
        }

        // ---------------------------------------------------------------- labels

        /// <summary>Snapshots of the baked people any of these cameras could see now (Unity world space).</summary>
        public void Snapshots(List<PersonSnapshot> into, IList<CameraSpec> cameras, float marginPx = 80f,
                              System.Func<Vector3, bool> keep = null)
        {
            float time = Time.time;
            for (int i = 0; i < _pos.Count; i++)
            {
                if (!_alive[i] || (keep != null && !keep(_pos[i]))) continue;
                bool seen = false;
                var centre = _pos[i] + Vector3.up;
                foreach (var cam in cameras)
                    if (cam.TryProject(centre, out var px) && px.x > -marginPx && px.y > -marginPx
                        && px.x < cam.Width + marginPx && px.y < cam.Height + marginPx) { seen = true; break; }
                if (!seen) continue;

                var clip = _clips[_clip[i]];
                int f = FrameAt(i, time);
                var m = _root[i];
                var kp = new Vector3[17];
                for (int k = 0; k < 17; k++) kp[k] = m.MultiplyPoint3x4(clip.Keypoints[f][k]);
                var outline = clip.Outline[f];
                var world = new Vector3[outline.Length];
                for (int v = 0; v < outline.Length; v++) world[v] = m.MultiplyPoint3x4(outline[v]);
                into.Add(new PersonSnapshot(FirstPid + i, kp, m.MultiplyPoint3x4(clip.Pelvis[f]), m.MultiplyPoint3x4(clip.Head[f]),
                                            world, "upright", clip.Idle ? "idle" : "dancing"));
            }
        }

        /// <summary>
        /// Whether another baked person's body (a vertical cylinder) stands between the camera and
        /// a point. Only the part of the ray below head height is walked.
        /// </summary>
        public bool Blocks(Vector3 camera, Vector3 point, int pid)
        {
            var dir = point - camera;
            float t0 = 0f;
            if (camera.y > BodyHeight && dir.y < 0f) t0 = Mathf.Clamp01((BodyHeight - camera.y) / dir.y);
            float length = dir.magnitude * (1f - t0);
            int steps = Mathf.Max(1, Mathf.CeilToInt(length / 0.2f));
            int own = pid - FirstPid;
            for (int s = 0; s < steps; s++)
            {
                float t = t0 + (1f - t0) * s / steps;
                var p = camera + dir * t;
                if (p.y > BodyHeight || p.y < 0f) continue;
                var key = new Vector2Int(Mathf.FloorToInt(p.x), Mathf.FloorToInt(p.z));
                for (int dx = -1; dx <= 1; dx++)
                    for (int dz = -1; dz <= 1; dz++)
                    {
                        if (!_bodyGrid.TryGetValue(new Vector2Int(key.x + dx, key.y + dz), out var list)) continue;
                        foreach (var j in list)
                        {
                            if (j == own || !_alive[j]) continue;
                            float ex = p.x - _pos[j].x, ez = p.z - _pos[j].z;
                            if (ex * ex + ez * ez < BodyRadius * BodyRadius) return true;
                        }
                    }
            }
            return false;
        }
    }

    /// <summary>Occlusion by the scene's colliders (world, PersonAgent capsules) and by the baked crowd.</summary>
    public sealed class CrowdOcclusion : IOcclusion
    {
        readonly IOcclusion _scene;
        readonly BakedCrowd _crowd;

        public CrowdOcclusion(IOcclusion scene, BakedCrowd crowd) { _scene = scene; _crowd = crowd; }

        public bool IsOccluded(Vector3 camera, Vector3 point, int pid) =>
            _scene.IsOccluded(camera, point, pid) || _crowd.Blocks(camera, point, pid);
    }
}
