using System.Collections.Generic;
using System.IO;
using FestPulse.Sim.Data;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>Materials and textures of the site scene, saved under Materials/Site.</summary>
    public static class SiteMaterials
    {
        const string Dir = "Assets/FestPulse/Materials/Site";

        static Material Load(string name)
        {
            if (!AssetDatabase.IsValidFolder(Dir)) AssetDatabase.CreateFolder("Assets/FestPulse/Materials", "Site");
            var path = $"{Dir}/{name}.mat";
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material != null) return material;
            material = new Material(Shader.Find("HDRP/Lit"));
            AssetDatabase.CreateAsset(material, path);
            return material;
        }

        public static Material Lit(string name, Color color, float smoothness = 0.1f, Texture2D map = null,
                                   float metallic = 0f)
        {
            var m = Load(name);
            m.SetColor("_BaseColor", color);
            m.SetFloat("_Smoothness", smoothness);
            m.SetFloat("_Metallic", metallic);
            m.SetTexture("_BaseColorMap", map);
            HDMaterial.ValidateMaterial(m);
            EditorUtility.SetDirty(m);
            return m;
        }

        /// <summary>A lit screen: its colour ignores the exposure, so it also reads in sunlight.</summary>
        public static Material Screen(string name, Color color, Texture2D map = null)
        {
            var m = Load(name);
            m.SetColor("_BaseColor", Color.black);
            m.SetFloat("_Smoothness", 0.2f);
            m.SetColor("_EmissiveColor", color.linear * 1.4f);
            m.SetFloat("_EmissiveExposureWeight", 0f);
            m.SetTexture("_EmissiveColorMap", map);
            HDMaterial.ValidateMaterial(m);
            EditorUtility.SetDirty(m);
            return m;
        }

        /// <summary>Tileable two-octave value noise between two colours.</summary>
        public static Texture2D Noise(string name, Color dark, Color light, int seed, int cells)
        {
            const int size = 512;
            var rng = new System.Random(seed);
            var coarse = Grid(rng, cells);
            var fine = Grid(rng, cells * 8);
            return Save(name, size, (x, y) =>
            {
                float u = x / (float)size, v = y / (float)size;
                float n = 0.6f * Sample(coarse, u, v) + 0.4f * Sample(fine, u, v);
                return Color.Lerp(dark, light, Mathf.Clamp01((n - 0.5f) * 1.6f + 0.5f));
            });
        }

        /// <summary>Abstract LED content: coloured bands seen through a grid of lamps.</summary>
        public static Texture2D Led(string name, Color a, Color b, Color c, float bands)
        {
            const int size = 512;
            return Save(name, size, (x, y) =>
            {
                float u = x / (float)size, v = y / (float)size;
                float wave = v * bands + 0.6f * Mathf.Sin((u - 0.5f) * 6.283f);
                float t = wave - Mathf.Floor(wave);
                var color = t < 0.45f ? Color.Lerp(a, b, t / 0.45f) : t < 0.6f ? c : Color.Lerp(b, a, (t - 0.6f) / 0.4f);
                bool lamp = x % 8 < 6 && y % 8 < 6;
                return lamp ? color : color * 0.25f;
            });
        }

        static float[,] Grid(System.Random rng, int n)
        {
            var g = new float[n, n];
            for (int i = 0; i < n; i++)
                for (int j = 0; j < n; j++) g[i, j] = (float)rng.NextDouble();
            return g;
        }

        static float Sample(float[,] g, float u, float v)
        {
            int n = g.GetLength(0);
            float x = u * n, y = v * n;
            int x0 = (int)x % n, y0 = (int)y % n, x1 = (x0 + 1) % n, y1 = (y0 + 1) % n;
            float fx = Mathf.SmoothStep(0f, 1f, x - (int)x), fy = Mathf.SmoothStep(0f, 1f, y - (int)y);
            return Mathf.Lerp(Mathf.Lerp(g[x0, y0], g[x1, y0], fx), Mathf.Lerp(g[x0, y1], g[x1, y1], fx), fy);
        }

        static Texture2D Save(string name, int size, System.Func<int, int, Color> pixel)
        {
            if (!AssetDatabase.IsValidFolder(Dir)) AssetDatabase.CreateFolder("Assets/FestPulse/Materials", "Site");
            var texture = new Texture2D(size, size, TextureFormat.RGB24, false);
            var pixels = new Color[size * size];
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++) pixels[y * size + x] = pixel(x, y);
            texture.SetPixels(pixels);
            var path = $"{Dir}/{name}.png";
            File.WriteAllBytes(path, texture.EncodeToPNG());
            Object.DestroyImmediate(texture);
            AssetDatabase.ImportAsset(path);
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }
    }

    /// <summary>
    /// Collects boxes, cylinders and flat shapes and emits one combined mesh per material, so the
    /// site stays cheap to draw. Coordinates are local to the parent the batch is emitted under.
    /// </summary>
    public sealed class MeshBatch
    {
        readonly Dictionary<Material, List<CombineInstance>> _parts = new Dictionary<Material, List<CombineInstance>>();

        static Mesh Builtin(string name) => Resources.GetBuiltinResource<Mesh>(name);

        void Add(Material material, Mesh mesh, Matrix4x4 matrix)
        {
            if (!_parts.TryGetValue(material, out var list)) _parts[material] = list = new List<CombineInstance>();
            list.Add(new CombineInstance { mesh = mesh, transform = matrix });
        }

        public void Box(Material material, Vector3 center, Vector3 size, Quaternion rotation) =>
            Add(material, Builtin("Cube.fbx"), Matrix4x4.TRS(center, rotation, size));

        public void Box(Material material, Vector3 center, Vector3 size) => Box(material, center, size, Quaternion.identity);

        /// <summary>A square bar from a to b.</summary>
        public void Beam(Material material, Vector3 a, Vector3 b, float thickness)
        {
            var d = b - a;
            if (d.sqrMagnitude < 1e-6f) return;
            Box(material, (a + b) / 2f, new Vector3(thickness, thickness, d.magnitude), Quaternion.LookRotation(d));
        }

        /// <summary>An upright cylinder standing on `foot`.</summary>
        public void Cylinder(Material material, Vector3 foot, float radius, float height) =>
            Add(material, Builtin("Cylinder.fbx"), Matrix4x4.TRS(foot + Vector3.up * (height / 2f), Quaternion.identity,
                                                                new Vector3(radius * 2f, height / 2f, radius * 2f)));

        /// <summary>A square truss tower: four legs, rungs and diagonals.</summary>
        public void Truss(Material material, Vector3 foot, float side, float height)
        {
            var h = side / 2f;
            var corners = new[] { new Vector3(-h, 0, -h), new Vector3(h, 0, -h), new Vector3(h, 0, h), new Vector3(-h, 0, h) };
            foreach (var c in corners) Beam(material, foot + c, foot + c + Vector3.up * height, 0.16f);
            for (float y = 0; y < height - 0.1f; y += side)
            {
                var top = Mathf.Min(y + side, height);
                for (int i = 0; i < 4; i++)
                {
                    var a = corners[i];
                    var b = corners[(i + 1) % 4];
                    Beam(material, foot + a + Vector3.up * top, foot + b + Vector3.up * top, 0.07f);
                    Beam(material, foot + a + Vector3.up * y, foot + b + Vector3.up * top, 0.07f);
                }
            }
        }

        /// <summary>A slab cut out of the local XY plane: `outline` extruded by `depth` around z.</summary>
        public void Slab(Material material, Vector2[] outline, float z, float depth)
        {
            var tris = Polygons.Triangulate(outline);
            var vertices = new List<Vector3>();
            var uvs = new List<Vector2>();
            var triangles = new List<int>();
            Rect r = BoundsOf(outline);
            for (int face = 0; face < 2; face++)
            {
                var start = vertices.Count;
                var fz = face == 0 ? z - depth / 2f : z + depth / 2f;
                foreach (var p in outline)
                {
                    vertices.Add(new Vector3(p.x, p.y, fz));
                    uvs.Add(new Vector2((p.x - r.xMin) / r.width, (p.y - r.yMin) / r.height));
                }
                // Triangulate gives clockwise triangles in the xy plane, which face -z.
                for (int i = 0; i < tris.Length; i += 3)
                    triangles.AddRange(face == 0
                        ? new[] { start + tris[i], start + tris[i + 1], start + tris[i + 2] }
                        : new[] { start + tris[i], start + tris[i + 2], start + tris[i + 1] });
            }
            var ccw = SignedArea(outline) > 0;
            for (int i = 0; i < outline.Length; i++)
            {
                var a = outline[ccw ? i : (i + 1) % outline.Length];
                var b = outline[ccw ? (i + 1) % outline.Length : i];
                Quad(vertices, uvs, triangles,
                     new Vector3(a.x, a.y, z - depth / 2f), new Vector3(b.x, b.y, z - depth / 2f),
                     new Vector3(b.x, b.y, z + depth / 2f), new Vector3(a.x, a.y, z + depth / 2f));
            }
            Add(material, NewMesh(vertices, uvs, triangles), Matrix4x4.identity);
        }

        /// <summary>A flat ground shape at height y; textures repeat every `tile` metres.</summary>
        public void Ground(Material material, Vector2[] outline, float y, float tile = 8f)
        {
            var vertices = new List<Vector3>();
            var uvs = new List<Vector2>();
            foreach (var p in outline)
            {
                vertices.Add(new Vector3(p.x, y, p.y));
                uvs.Add(p / tile);
            }
            Add(material, NewMesh(vertices, uvs, new List<int>(Polygons.Triangulate(outline))), Matrix4x4.identity);
        }

        /// <summary>A flat strip of `width` along a ground line.</summary>
        public void Ribbon(Material material, IReadOnlyList<Vector2> line, float width, float y, float tile = 4f)
        {
            var vertices = new List<Vector3>();
            var uvs = new List<Vector2>();
            var triangles = new List<int>();
            for (int i = 0; i + 1 < line.Count; i++)
            {
                Vector2 a = line[i], b = line[i + 1], d = (b - a).normalized;
                var side = new Vector2(-d.y, d.x) * (width / 2f);
                var ends = new[] { a - d * (width * 0.3f) + side, b + d * (width * 0.3f) + side,
                                   b + d * (width * 0.3f) - side, a - d * (width * 0.3f) - side };
                var start = vertices.Count;
                foreach (var p in ends)
                {
                    vertices.Add(new Vector3(p.x, y + 0.0005f * (i % 3), p.y));
                    uvs.Add(p / tile);
                }
                triangles.AddRange(new[] { start, start + 1, start + 2, start, start + 2, start + 3 });
            }
            if (vertices.Count > 0) Add(material, NewMesh(vertices, uvs, triangles), Matrix4x4.identity);
        }

        /// <summary>A building block: the ground footprint raised to `height`.</summary>
        public void Block(Material material, Vector2[] footprint, float height)
        {
            Ground(material, footprint, height);
            var vertices = new List<Vector3>();
            var uvs = new List<Vector2>();
            var triangles = new List<int>();
            var ccw = SignedArea(footprint) > 0;
            for (int i = 0; i < footprint.Length; i++)
            {
                var a = footprint[ccw ? i : (i + 1) % footprint.Length];
                var b = footprint[ccw ? (i + 1) % footprint.Length : i];
                Quad(vertices, uvs, triangles, new Vector3(a.x, 0, a.y), new Vector3(b.x, 0, b.y),
                     new Vector3(b.x, height, b.y), new Vector3(a.x, height, a.y));
            }
            Add(material, NewMesh(vertices, uvs, triangles), Matrix4x4.identity);
        }

        static void Quad(List<Vector3> v, List<Vector2> uv, List<int> t, Vector3 a, Vector3 b, Vector3 c, Vector3 d)
        {
            var i = v.Count;
            v.AddRange(new[] { a, b, c, d });
            uv.AddRange(new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(1, 1), new Vector2(0, 1) });
            t.AddRange(new[] { i, i + 1, i + 2, i, i + 2, i + 3 });
        }

        static float SignedArea(Vector2[] p)
        {
            float area = 0f;
            for (int i = 0; i < p.Length; i++)
            {
                var a = p[i];
                var b = p[(i + 1) % p.Length];
                area += a.x * b.y - b.x * a.y;
            }
            return area / 2f;
        }

        static Rect BoundsOf(Vector2[] p)
        {
            Vector2 min = p[0], max = p[0];
            foreach (var q in p) { min = Vector2.Min(min, q); max = Vector2.Max(max, q); }
            return Rect.MinMaxRect(min.x, min.y, max.x, max.y);
        }

        static Mesh NewMesh(List<Vector3> vertices, List<Vector2> uvs, List<int> triangles)
        {
            var mesh = new Mesh { indexFormat = IndexFormat.UInt32 };
            mesh.SetVertices(vertices);
            mesh.SetUVs(0, uvs);
            mesh.SetTriangles(triangles, 0);
            mesh.RecalculateNormals();
            mesh.RecalculateTangents();
            return mesh;
        }

        /// <summary>Creates `name` under parent. With solid, its meshes block camera rays (occlusion).</summary>
        public GameObject Emit(Transform parent, string name, bool solid)
        {
            var root = new GameObject(name);
            root.transform.SetParent(parent, false);
            foreach (var part in _parts)
            {
                var mesh = new Mesh { name = $"{name}_{part.Key.name}", indexFormat = IndexFormat.UInt32 };
                mesh.CombineMeshes(part.Value.ToArray(), true, true);
                var go = new GameObject(part.Key.name, typeof(MeshFilter), typeof(MeshRenderer));
                go.transform.SetParent(root.transform, false);
                go.GetComponent<MeshFilter>().sharedMesh = mesh;
                go.GetComponent<MeshRenderer>().sharedMaterial = part.Key;
                if (solid) go.AddComponent<MeshCollider>().sharedMesh = mesh;
                go.isStatic = true;
            }
            _parts.Clear();
            return root;
        }
    }
}
