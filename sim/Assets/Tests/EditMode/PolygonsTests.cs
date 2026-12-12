using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;

namespace FestPulse.Sim.Tests
{
    public class PolygonsTests
    {
        // An L of three unit squares, listed counter-clockwise.
        static readonly Vector2[] Ell =
        {
            new Vector2(0, 0), new Vector2(2, 0), new Vector2(2, 1),
            new Vector2(1, 1), new Vector2(1, 2), new Vector2(0, 2),
        };

        [TestCase(false)]
        [TestCase(true)]
        public void AConcavePolygonIsCutIntoTrianglesThatFaceUpOnTheGround(bool reversed)
        {
            var points = (Vector2[])Ell.Clone();
            if (reversed) System.Array.Reverse(points);
            var triangles = Polygons.Triangulate(points);
            Assert.AreEqual(4 * 3, triangles.Length);
            var total = 0f;
            for (var i = 0; i < triangles.Length; i += 3)
            {
                Vector2 a = points[triangles[i]], b = points[triangles[i + 1]], c = points[triangles[i + 2]];
                var signed = ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)) / 2f;
                Assert.Less(signed, 0f, "clockwise seen from above, or Unity culls the face");
                total -= signed;
            }
            Assert.AreEqual(3f, total, 1e-4f);
        }
    }
}
