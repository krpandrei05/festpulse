using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using YamlDotNet.Core;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace FestPulse.Sim.Data
{
    /// <summary>A site or sensor file that cannot be used; the message says why.</summary>
    public class SiteError : Exception { public SiteError(string message) : base(message) { } }

    public sealed class GeoPoint
    {
        public double? Lat { get; set; }
        public double? Lon { get; set; }
    }

    /// <summary>Anything in the site file with an id and a ground polygon ([x, y] points).</summary>
    public class SiteArea
    {
        public string Id { get; set; }
        public List<double[]> Polygon { get; set; }

        public bool Contains(double x, double y)
        {
            var inside = false;
            for (int i = 0, j = Polygon.Count - 1; i < Polygon.Count; j = i++)
            {
                double[] a = Polygon[j], b = Polygon[i];
                if ((a[1] > y) != (b[1] > y) && x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
                    inside = !inside;
            }
            return inside;
        }
    }

    public sealed class SiteZone : SiteArea
    {
        public string Name { get; set; }
        public List<string> Adjacent { get; set; } = new List<string>();
        public string Stage { get; set; }
        public string OwnerNode { get; set; }
    }

    public sealed class RestrictedArea : SiteArea
    {
        public string Zone { get; set; }
    }

    public sealed class Obstacle : SiteArea
    {
        public string Kind { get; set; }
    }

    public sealed class Fence
    {
        public string Id { get; set; }
        public string Kind { get; set; }            // perimeter | barrier
        public List<double[]> Points { get; set; }  // polyline; a closed fence repeats its first point
    }

    public sealed class Walkable
    {
        public List<Obstacle> Obstacles { get; set; } = new List<Obstacle>();
    }

    public sealed class SiteStage
    {
        public string Id { get; set; }
        public string Name { get; set; }
        public double[] Position { get; set; }
        public List<string> FrontZones { get; set; }
    }

    public sealed class Landmark
    {
        public string Id { get; set; }
        public string Name { get; set; }
        public double[] Point { get; set; }
        public double Facing { get; set; }
    }

    public sealed class PatrolStop
    {
        public double[] Position { get; set; }  // site frame [x, y, z]
        public double HeadingDeg { get; set; }
        public double PitchDeg { get; set; }
    }

    public sealed class PatrolRoute
    {
        public string Id { get; set; }
        public string Drone { get; set; }
        public string Zone { get; set; }
        public double DwellS { get; set; }
        public List<PatrolStop> Stops { get; set; }
    }

    public sealed class TetherPoint
    {
        public string Drone { get; set; }
        public string Zone { get; set; }
        public double[] Position { get; set; }
    }

    /// <summary>The part of `flight` the simulator flies; the services also read the rest.</summary>
    public sealed class Flight
    {
        public List<TetherPoint> TetherPoints { get; set; } = new List<TetherPoint>();
        public List<PatrolRoute> PatrolRoutes { get; set; } = new List<PatrolRoute>();
    }

    /// <summary>
    /// config/site.yaml (docs/architecture.md sections 4 and 5), the C# twin of
    /// contracts/python/fp_contracts/site.py; both are tested against contracts/examples/site/.
    /// Positions are in the site frame: x east, y north, metres from the geo origin.
    /// </summary>
    public sealed class SiteConfig
    {
        public GeoPoint GeoOrigin { get; set; }
        public double[] Bounds { get; set; }  // x_min, y_min, x_max, y_max
        public double GroundCellM { get; set; }
        public List<SiteZone> Zones { get; set; }
        public List<SiteStage> Stages { get; set; } = new List<SiteStage>();
        public List<RestrictedArea> RestrictedAreas { get; set; } = new List<RestrictedArea>();
        public List<Fence> Fences { get; set; } = new List<Fence>();
        public Walkable Walkable { get; set; } = new Walkable();
        public List<Landmark> Landmarks { get; set; } = new List<Landmark>();
        public Flight Flight { get; set; } = new Flight();

        public static SiteConfig Load(string path)
        {
            var site = Yaml.Read<SiteConfig>(path);
            var problem = site.Problems().FirstOrDefault();
            if (problem != null) throw new SiteError($"{path}: {problem}");
            return site;
        }

        /// <summary>Id of the first listed zone containing the point, so a catch-all zone goes last.</summary>
        public string ZoneAt(double x, double y) => Zones.FirstOrDefault(z => z.Contains(x, y))?.Id;

        public (double x, double y) ToSite(double lat, double lon)
        {
            var (perLat, perLon) = MetresPerDegree();
            return ((lon - GeoOrigin.Lon.Value) * perLon, (lat - GeoOrigin.Lat.Value) * perLat);
        }

        public (double lat, double lon) ToGeo(double x, double y)
        {
            var (perLat, perLon) = MetresPerDegree();
            return (GeoOrigin.Lat.Value + y / perLat, GeoOrigin.Lon.Value + x / perLon);
        }

        // WGS84 metres per degree of latitude and of longitude at the origin: a flat local frame.
        (double perLat, double perLon) MetresPerDegree()
        {
            var phi = GeoOrigin.Lat.Value * Math.PI / 180;
            return (111132.92 - 559.82 * Math.Cos(2 * phi) + 1.175 * Math.Cos(4 * phi),
                    111412.84 * Math.Cos(phi) - 93.5 * Math.Cos(3 * phi));
        }

        IEnumerable<string> Problems()
        {
            if (GeoOrigin?.Lat == null || GeoOrigin.Lon == null) { yield return "geo_origin is missing"; yield break; }
            if (Bounds == null || Bounds.Length != 4) { yield return "bounds needs [x_min, y_min, x_max, y_max]"; yield break; }
            if (GroundCellM <= 0) yield return "ground_cell_m is missing";
            if (Zones == null) { yield return "zones are missing"; yield break; }

            var lists = new (string what, IEnumerable<string> ids)[]
            {
                ("zone", Zones.Select(z => z.Id)), ("stage", Stages.Select(s => s.Id)),
                ("restricted area", RestrictedAreas.Select(a => a.Id)),
                ("obstacle", Walkable.Obstacles.Select(o => o.Id)), ("landmark", Landmarks.Select(l => l.Id)),
            };
            foreach (var (what, ids) in lists)
                foreach (var dup in ids.GroupBy(i => i).Where(g => g.Count() > 1))
                    yield return $"duplicate {what} id {dup.Key}";

            foreach (var item in Zones.Cast<SiteArea>().Concat(RestrictedAreas).Concat(Walkable.Obstacles))
            {
                if (item.Id == null) { yield return "an entry has no id"; yield break; }
                if (item.Polygon == null || item.Polygon.Count < 3 || item.Polygon.Any(p => p.Length != 2))
                {
                    yield return $"{item.Id}: a polygon needs at least 3 points";
                    yield break;
                }
                if (CrossesItself(item.Polygon)) yield return $"{item.Id}: the polygon crosses itself";
                if (!item.Polygon.All(p => InBounds(p[0], p[1]))) yield return $"{item.Id}: polygon point outside bounds";
            }

            foreach (var fence in Fences)
            {
                if (fence.Points == null || fence.Points.Count < 2 || fence.Points.Any(p => p.Length != 2))
                    yield return $"{fence.Id}: a fence line needs at least 2 points";
                else if (!fence.Points.All(p => InBounds(p[0], p[1])))
                    yield return $"{fence.Id}: fence point outside bounds";
            }

            foreach (var route in Flight.PatrolRoutes)
            {
                if (route.Drone == null || route.DwellS <= 0 || route.Stops == null || route.Stops.Count == 0)
                    yield return $"{route.Id}: a patrol route needs a drone, dwell_s and stops";
                else if (!route.Stops.All(s => s.Position?.Length == 3 && InBounds(s.Position[0], s.Position[1])))
                    yield return $"{route.Id}: a stop needs a position [x, y, z] inside bounds";
            }

            var zones = new Dictionary<string, SiteZone>();
            foreach (var z in Zones) zones[z.Id] = z;
            var stages = new HashSet<string>(Stages.Select(s => s.Id));
            foreach (var zone in Zones)
            {
                if (zone.Name == null || zone.OwnerNode == null) yield return $"{zone.Id}: name or owner_node is missing";
                foreach (var other in zone.Adjacent)
                {
                    if (!zones.ContainsKey(other)) yield return $"{zone.Id}: unknown zone {other} in adjacent";
                    else if (!zones[other].Adjacent.Contains(zone.Id))
                        yield return $"adjacency is not symmetric: {zone.Id} -> {other}";
                }
                if (zone.Stage != null && !stages.Contains(zone.Stage)) yield return $"{zone.Id}: unknown stage {zone.Stage}";
            }
            foreach (var area in RestrictedAreas)
                if (area.Zone == null || !zones.ContainsKey(area.Zone)) yield return $"{area.Id}: unknown zone {area.Zone}";
            foreach (var stage in Stages)
                foreach (var front in stage.FrontZones ?? new List<string>())
                {
                    if (!zones.ContainsKey(front)) yield return $"{stage.Id}: unknown zone {front} in front_zones";
                    else if (zones[front].Stage != stage.Id)
                        yield return $"{front} is a front zone of {stage.Id} but does not name it";
                }
        }

        internal bool InBounds(double x, double y) =>
            x >= Bounds[0] && x <= Bounds[2] && y >= Bounds[1] && y <= Bounds[3];

        static bool CrossesItself(List<double[]> p)
        {
            double Side(double[] a, double[] b, double[] c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
            var n = p.Count;
            for (var i = 0; i < n; i++)
                for (var j = i + 2; j < n; j++)
                {
                    double[] a = p[i], b = p[(i + 1) % n], c = p[j], d = p[(j + 1) % n];
                    if (Side(a, b, c) * Side(a, b, d) < 0 && Side(c, d, a) * Side(c, d, b) < 0) return true;
                }
            return false;
        }
    }

    public sealed class SensorMount
    {
        public double[] Position { get; set; }  // site frame [x, y, z]
        public double HeadingDeg { get; set; }  // clockwise from north
        public double PitchDeg { get; set; }    // negative looks down
    }

    /// <summary>One camera of config/sensors.yaml.</summary>
    public sealed class SensorConfig
    {
        public string Id { get; set; }
        public string Kind { get; set; }      // fixed | tethered | free
        public string Modality { get; set; }  // rgb | thermal
        public string Drone { get; set; }
        public string Model { get; set; }
        public double Fps { get; set; }
        public int[] Image { get; set; }      // width, height
        public double VfovDeg { get; set; }
        public SensorMount Mount { get; set; }

        sealed class SensorFile
        {
            public List<SensorConfig> Sensors { get; set; }
        }

        /// <summary>With `site`, mounts must lie inside its bounds.</summary>
        public static List<SensorConfig> Load(string path, SiteConfig site = null)
        {
            var sensors = Yaml.Read<SensorFile>(path).Sensors;
            var problem = sensors == null ? "sensors are missing" : Problems(sensors, site).FirstOrDefault();
            if (problem != null) throw new SiteError($"{path}: {problem}");
            return sensors;
        }

        static IEnumerable<string> Problems(List<SensorConfig> sensors, SiteConfig site)
        {
            foreach (var dup in sensors.GroupBy(s => s.Id).Where(g => g.Count() > 1))
                yield return $"duplicate sensor id {dup.Key}";
            foreach (var s in sensors)
            {
                if (s.Kind != "fixed" && s.Kind != "tethered" && s.Kind != "free") yield return $"{s.Id}: unknown kind {s.Kind}";
                if (s.Modality != "rgb" && s.Modality != "thermal") yield return $"{s.Id}: unknown modality {s.Modality}";
                if (s.Model == null || s.Fps <= 0 || s.VfovDeg <= 0 || s.Image?.Length != 2)
                    yield return $"{s.Id}: model, fps, image and vfov_deg are required";
                if (s.Kind == "fixed" && s.Mount?.Position?.Length != 3) yield return $"{s.Id}: a fixed camera needs a mount";
                if (s.Kind != "fixed" && s.Drone == null) yield return $"{s.Id}: a {s.Kind} camera needs a drone";
                if (site != null && s.Mount?.Position?.Length == 3 && !site.InBounds(s.Mount.Position[0], s.Mount.Position[1]))
                    yield return $"{s.Id}: mount outside bounds";
            }
        }
    }

    static class Yaml
    {
        public static T Read<T>(string path) where T : class
        {
            var reader = new DeserializerBuilder()
                .WithNamingConvention(UnderscoredNamingConvention.Instance)
                .IgnoreUnmatchedProperties()
                .Build();
            try
            {
                return reader.Deserialize<T>(File.ReadAllText(path)) ?? throw new SiteError($"{path}: the file is empty");
            }
            catch (YamlException e)
            {
                throw new SiteError($"{path}: {e.Message} {e.InnerException?.Message}");
            }
        }
    }
}
