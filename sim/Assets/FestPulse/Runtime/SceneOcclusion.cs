using System.Collections.Generic;
using FestPulse.Sim.Data;
using UnityEngine;

namespace FestPulse.Sim.Runtime
{
    /// <summary>
    /// A keypoint is occluded when a ray from the camera hits any collider other than the person's
    /// own body before reaching it: other people's capsules or the world. Self-occlusion is not modelled.
    /// </summary>
    public sealed class SceneOcclusion : IOcclusion
    {
        readonly Dictionary<int, Collider> _bodies = new Dictionary<int, Collider>();
        readonly RaycastHit[] _hits = new RaycastHit[32];

        public SceneOcclusion(IEnumerable<PersonAgent> people)
        {
            foreach (var p in people) _bodies[p.Pid] = p.Body;
        }

        public bool IsOccluded(Vector3 camera, Vector3 point, int pid)
        {
            var dir = point - camera;
            float dist = dir.magnitude;
            if (dist < 1e-3f) return false;
            _bodies.TryGetValue(pid, out var own);
            int n = Physics.RaycastNonAlloc(camera, dir / dist, _hits, dist - 0.05f,
                                            Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
                if (_hits[i].collider != own) return true;
            return false;
        }
    }
}
