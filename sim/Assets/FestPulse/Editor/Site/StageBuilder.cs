using UnityEngine;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// Stage geometry in the stage's own frame: +z toward the audience, +x to the right seen from
    /// the stage, the stage position of site.yaml at the origin.
    /// </summary>
    public sealed class StageBuilder
    {
        readonly Material _black, _truss, _metal, _screenA, _screenB, _screenC, _white, _cyan;

        public StageBuilder()
        {
            var purple = new Color(0.35f, 0.05f, 0.75f);
            var magenta = new Color(1f, 0.15f, 0.6f);
            var cyan = new Color(0.1f, 0.85f, 1f);
            var blue = new Color(0.05f, 0.1f, 0.5f);
            _black = SiteMaterials.Lit("StageBlack", new Color(0.035f, 0.035f, 0.04f), 0.25f);
            _truss = SiteMaterials.Lit("Truss", new Color(0.55f, 0.57f, 0.6f), 0.55f, null, 0.9f);
            _metal = SiteMaterials.Lit("SpeakerGrey", new Color(0.08f, 0.08f, 0.09f), 0.35f);
            _screenA = SiteMaterials.Screen("LedBlades", Color.white, SiteMaterials.Led("LedBlades", purple, magenta, cyan, 5f));
            _screenB = SiteMaterials.Screen("LedSide", Color.white, SiteMaterials.Led("LedSide", blue, purple, magenta, 3f));
            _screenC = SiteMaterials.Screen("LedBack", new Color(0.55f, 0.55f, 0.55f), SiteMaterials.Led("LedBack", blue, purple, blue, 2f));
            _white = SiteMaterials.Screen("LedWhite", new Color(0.85f, 0.95f, 1f));
            _cyan = SiteMaterials.Screen("LedCyan", cyan);
        }

        /// <summary>
        /// The Beach, Please! main stage, after the 2026 photo: a fan of pointed LED blades on truss
        /// around an inverted triangle, side screens, low wings, a catwalk into the Golden Circle.
        /// Footprint from the festival map; heights are estimates.
        /// </summary>
        public void Main(Transform parent)
        {
            var b = new MeshBatch();
            b.Box(_black, new Vector3(0, 1.25f, 5), new Vector3(66, 2.5f, 28));
            b.Box(_cyan, new Vector3(0, 2.3f, 19.05f), new Vector3(66, 0.18f, 0.1f));

            // Catwalk with a round tip.
            b.Box(_black, new Vector3(0, 0.9f, 36), new Vector3(6, 1.8f, 34));
            b.Cylinder(_black, new Vector3(0, 0, 53), 3.5f, 1.5f);
            foreach (var x in new[] { -3f, 3f }) b.Box(_cyan, new Vector3(x, 1.72f, 34), new Vector3(0.12f, 0.12f, 30));

            // Back wall of screens and the DJ booth in front of it.
            b.Box(_screenC, new Vector3(0, 6, -7), new Vector3(60, 7, 0.4f));
            b.Box(_black, new Vector3(0, 3.3f, 2), new Vector3(9, 1.6f, 2.4f));
            b.Box(_screenA, new Vector3(0, 3.3f, 3.25f), new Vector3(8.6f, 1.3f, 0.1f));

            // The fan: angle from vertical, length of each blade from the hub.
            var hub = new Vector2(0, 8);
            var blades = new[] { (-80f, 24f), (-60f, 17f), (-40f, 21f), (-20f, 15f), (0f, 17f),
                                 (20f, 15f), (40f, 21f), (60f, 17f), (80f, 24f) };
            for (int i = 0; i < blades.Length; i++)
            {
                var (angle, length) = blades[i];
                var dir = new Vector2(Mathf.Sin(angle * Mathf.Deg2Rad), Mathf.Cos(angle * Mathf.Deg2Rad));
                var side = new Vector2(dir.y, -dir.x);
                var z = -5.2f - 0.5f * (i % 2);
                var outline = new[]
                {
                    hub + dir * 5f - side * 1.1f, hub + dir * 5f + side * 1.1f,
                    hub + dir * (length * 0.82f) + side * 2.6f, hub + dir * length,
                    hub + dir * (length * 0.82f) - side * 2.6f,
                };
                b.Slab(_screenA, outline, z, 0.4f);
                // A bright edge along each blade and the truss that carries it.
                b.Beam(_white, At(outline[1], z + 0.3f), At(outline[2], z + 0.3f), 0.18f);
                b.Beam(_white, At(outline[0], z + 0.3f), At(outline[4], z + 0.3f), 0.18f);
                b.Beam(_truss, At(hub + dir * 3f, -8.2f), At(hub + dir * length, -8.2f), 0.5f);
            }

            // Inverted triangle in the middle: a lit frame around a dark core, no logo.
            b.Slab(_white, new[] { new Vector2(-6.5f, 13.5f), new Vector2(6.5f, 13.5f), new Vector2(0, 3.8f) }, -4.3f, 0.5f);
            b.Slab(_black, new[] { new Vector2(-4.6f, 12.5f), new Vector2(4.6f, 12.5f), new Vector2(0, 5.6f) }, -4f, 0.3f);

            // Truss towers behind and beside the deck.
            foreach (var x in new[] { -31f, -18f, -7f, 7f, 18f, 31f })
                b.Truss(_truss, new Vector3(x, 0, -8), 1.6f, Mathf.Abs(x) < 10 ? 24 : 19);
            b.Beam(_truss, new Vector3(-31, 19, -8), new Vector3(31, 19, -8), 0.6f);

            foreach (var s in new[] { -1f, 1f })
            {
                // Side screens, turned slightly toward the pit.
                var turn = Quaternion.Euler(0, -s * 10f, 0);
                var at = new Vector3(s * 26.5f, 11, 11);
                b.Box(_black, at - turn * Vector3.forward * 0.4f, new Vector3(11.8f, 14.8f, 0.5f), turn);
                b.Box(_screenB, at, new Vector3(11, 14, 0.2f), turn);
                b.Truss(_truss, new Vector3(s * 33, 0, 10), 1.6f, 20);
                LineArray(b, new Vector3(s * 34.5f, 17, 12), 10);

                // Low wings out to the edges of the footprint.
                for (float x = 40; x <= 88; x += 12) b.Truss(_truss, new Vector3(s * x, 0, -1), 1.4f, 11);
                b.Beam(_truss, new Vector3(s * 34, 11, -1), new Vector3(s * 88, 11, -1), 0.45f);
                b.Box(_black, new Vector3(s * 62, 1, 0), new Vector3(56, 2, 5));
                b.Box(_screenB, new Vector3(s * 52, 7, 0), new Vector3(10, 7, 0.3f));
                b.Box(_screenC, new Vector3(s * 76, 6, 0), new Vector3(10, 6, 0.3f));
                foreach (var x in new[] { 44f, 64f, 84f })
                    b.Slab(_screenA, new[] { new Vector2(s * x - 1.8f, 3), new Vector2(s * x + 1.8f, 3),
                                             new Vector2(s * x + s * 2.5f, 15) }, 0.4f, 0.3f);

                // Subwoofers in the pit in front of the deck.
                for (float x = 6; x <= 30; x += 3) b.Box(_metal, new Vector3(s * x, 0.45f, 20), new Vector3(2.2f, 0.9f, 1));
            }
            b.Emit(parent, "MainStageGeometry", true);
        }

        /// <summary>A secondary stage: deck, screen wall, roof on four towers, line arrays.</summary>
        public void Simple(Transform parent, float width, float z0, float z1)
        {
            var b = new MeshBatch();
            float depth = z1 - z0, zc = (z0 + z1) / 2f, hw = width / 2f;
            b.Box(_black, new Vector3(0, 1, zc), new Vector3(width, 2, depth));
            b.Box(_cyan, new Vector3(0, 1.85f, z1 + 0.05f), new Vector3(width, 0.15f, 0.1f));
            b.Box(_screenB, new Vector3(0, 7, z0 + 0.6f), new Vector3(width * 0.8f, 9, 0.3f));
            b.Box(_black, new Vector3(0, 13, zc), new Vector3(width + 2, 0.8f, depth));
            b.Box(_white, new Vector3(0, 12.9f, z1 + 0.1f), new Vector3(width + 2, 0.25f, 0.1f));
            foreach (var s in new[] { -1f, 1f })
            {
                b.Truss(_truss, new Vector3(s * hw, 0, z0 + 0.8f), 1.2f, 13);
                b.Truss(_truss, new Vector3(s * hw, 0, z1 - 0.8f), 1.2f, 13);
                b.Box(_screenA, new Vector3(s * (hw - 3), 6, z0 + 1.2f), new Vector3(3, 8, 0.2f));
                LineArray(b, new Vector3(s * (hw + 1.5f), 11, z1), 7);
            }
            b.Emit(parent, "StageGeometry", true);
        }

        /// <summary>Speaker boxes hung in a curve below `top`, firing toward +z.</summary>
        public void LineArray(MeshBatch b, Vector3 top, int boxes)
        {
            var at = top;
            for (int i = 0; i < boxes; i++)
            {
                var tilt = Quaternion.Euler(1.5f * i, 0, 0);
                b.Box(_metal, at, new Vector3(1.3f, 0.42f, 0.7f), tilt);
                at -= tilt * Vector3.up * 0.46f;
            }
        }

        static Vector3 At(Vector2 p, float z) => new Vector3(p.x, p.y, z);
    }
}
