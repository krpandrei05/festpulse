using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// A zone or restricted area of config/site.yaml placed in the scene under its id; the outline
    /// shows as a gizmo.
    /// </summary>
    public class SiteAreaMarker : MonoBehaviour
    {
        public string Id;
        public bool Restricted;
        [Tooltip("Site-frame x (east) and y (north), metres.")]
        public Vector2[] Polygon;

        void OnDrawGizmos()
        {
            if (Polygon == null) return;
            Gizmos.color = Restricted ? Color.red : Color.cyan;
            for (int i = 0; i < Polygon.Length; i++)
            {
                Vector2 a = Polygon[i], b = Polygon[(i + 1) % Polygon.Length];
                Gizmos.DrawLine(new Vector3(a.x, 1f, a.y), new Vector3(b.x, 1f, b.y));
            }
        }
    }
}
