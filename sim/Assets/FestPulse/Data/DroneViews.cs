using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    /// <summary>A drone camera where it films from: a counting drone's mount, or one patrol stop.</summary>
    public sealed class DroneView
    {
        public string SensorId;
        public string Kind;           // "tethered" (counting) | "drone" (patrol)
        public Vector3 Position;      // Unity world
        public Quaternion Rotation;
        public float VfovDeg;
        public int Width, Height;
        public float Fps;             // images per second

        public CameraSpec Spec()
        {
            float fy = Height * 0.5f / Mathf.Tan(VfovDeg * 0.5f * Mathf.Deg2Rad);
            return new CameraSpec(Position, Rotation, Width, Height, fy, fy, Width * 0.5f, Height * 0.5f);
        }

        public bool Sees(Vector3 point) =>
            Spec().TryProject(point, out var p) && p.x >= 0f && p.x <= Width && p.y >= 0f && p.y <= Height;
    }

    /// <summary>The final drone positions of config/ and which of them film a spot.</summary>
    public static class DroneViews
    {
        /// <summary>Counting drones are those in flight.tether_points; patrol drones give one view per stop.</summary>
        public static List<DroneView> From(SiteConfig site, IReadOnlyList<SensorConfig> sensors)
        {
            var views = new List<DroneView>();
            foreach (var tether in site.Flight.TetherPoints)
            {
                var sensor = sensors.First(s => s.Drone == tether.Drone);
                var m = sensor.Mount;
                views.Add(View(sensor, "tethered", m.Position, m.HeadingDeg, m.PitchDeg));
            }
            foreach (var route in site.Flight.PatrolRoutes)
            {
                var sensor = sensors.First(s => s.Drone == route.Drone);
                views.AddRange(route.Stops.Select(s => View(sensor, "drone", s.Position, s.HeadingDeg, s.PitchDeg)));
            }
            return views;
        }

        /// <summary>
        /// The counting view and the patrol stop for an event at `spot`: of those that see it, the
        /// one closest over the ground; if none does, the closest.
        /// </summary>
        public static (DroneView counting, DroneView patrol) For(IReadOnlyList<DroneView> views, Vector3 spot)
        {
            DroneView Best(string kind) => views.Where(v => v.Kind == kind)
                .OrderByDescending(v => v.Sees(spot))
                .ThenBy(v => new Vector2(v.Position.x - spot.x, v.Position.z - spot.z).sqrMagnitude)
                .First();
            return (Best("tethered"), Best("drone"));
        }

        static DroneView View(SensorConfig s, string kind, double[] position, double heading, double pitch) => new DroneView
        {
            SensorId = s.Id, Kind = kind,
            Position = SiteFrame.ToUnity(position[0], position[1], position[2]),
            Rotation = Quaternion.Euler(-(float)pitch, (float)heading, 0f),
            VfovDeg = (float)s.VfovDeg, Width = s.Image[0], Height = s.Image[1], Fps = (float)s.Fps,
        };
    }
}
