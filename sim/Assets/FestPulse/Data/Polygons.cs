using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    public static class Polygons
    {
        /// <summary>
        /// Ear clipping of a simple ground polygon in the site plane. Returns indices into
        /// `points`, three per triangle, clockwise seen from above (Unity's front face).
        /// </summary>
        public static int[] Triangulate(IReadOnlyList<Vector2> points)
        {
            var left = new List<int>();
            for (var i = 0; i < points.Count; i++) left.Add(i);
            var area = 0f;
            for (var i = 0; i < points.Count; i++) area += Cross(Vector2.zero, points[i], points[(i + 1) % points.Count]);
            if (area < 0) left.Reverse();  // work counter-clockwise

            var triangles = new List<int>();
            while (left.Count > 3)
            {
                var clipped = false;
                for (var i = 0; i < left.Count && !clipped; i++)
                {
                    int ia = left[(i + left.Count - 1) % left.Count], ib = left[i], ic = left[(i + 1) % left.Count];
                    Vector2 a = points[ia], b = points[ib], c = points[ic];
                    var turn = Cross(a, b, c);
                    if (turn < 0) continue;  // reflex corner
                    var empty = true;
                    foreach (var j in left)
                    {
                        var p = points[j];
                        if (p == a || p == b || p == c) continue;
                        if (Cross(a, b, p) >= 0 && Cross(b, c, p) >= 0 && Cross(c, a, p) >= 0) { empty = false; break; }
                    }
                    if (!empty) continue;
                    if (turn > 0) triangles.AddRange(new[] { ia, ic, ib });
                    left.RemoveAt(i);
                    clipped = true;
                }
                if (!clipped) break;  // self-touching outline: keep what was cut
            }
            if (left.Count == 3 && Cross(points[left[0]], points[left[1]], points[left[2]]) > 0)
                triangles.AddRange(new[] { left[0], left[2], left[1] });
            return triangles.ToArray();
        }

        static float Cross(Vector2 a, Vector2 b, Vector2 c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
    }
}
