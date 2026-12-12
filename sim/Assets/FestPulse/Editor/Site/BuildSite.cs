using System.Collections.Generic;
using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using FestPulse.Sim.Runtime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace FestPulse.Sim.EditorTools
{
    /// <summary>
    /// FestPulse > Build Site: generates Scenes/FestivalSite.unity from config/site.yaml,
    /// config/sensors.yaml and the visual-only files in Scenery/. The scene is output: change the
    /// files or this builder and build again, do not edit it by hand.
    /// </summary>
    public static class BuildSite
    {
        public const string ScenePath = "Assets/FestPulse/Scenes/FestivalSite.unity";
        const string Rocketbox = "Assets/ThirdParty/Rocketbox/Avatars/";
        static readonly string[] Avatars =
        {
            "Female_Party_01", "Female_Party_02", "Female_Adult_01", "Male_Adult_01", "Male_Adult_02", "Male_Adult_03",
        };

        sealed class OsmPath { public float Width { get; set; } public List<float[]> Points { get; set; } }
        sealed class Osm
        {
            public List<OsmPath> Paths { get; set; }
            public List<List<float[]>> Grass { get; set; }
            public List<List<float[]>> Rails { get; set; }
            public List<List<float[]>> Buildings { get; set; }
            public List<List<float[]>> Parking { get; set; }
            public List<float[]> Coastline { get; set; }
        }
        sealed class Wheel { public float[] Point { get; set; } public float HeadingDeg { get; set; } public float Radius { get; set; } }
        sealed class CarPark
        {
            public float[] Point { get; set; }
            public float HeadingDeg { get; set; }
            public int Rows { get; set; }
            public int Columns { get; set; }
        }
        sealed class Decor
        {
            public Wheel FerrisWheel { get; set; }
            public List<float[]> Rides { get; set; }
            public List<float[]> Bars { get; set; }
            public List<float[]> FoodStalls { get; set; }
            public CarPark CarPark { get; set; }
        }

        static SiteConfig _site;
        static Material _dirt, _grass, _paving, _asphalt, _outside, _sea, _fence, _barrier, _steel, _wood,
                        _white, _red, _yellow, _blue, _dark, _plaster;

        [MenuItem("FestPulse/Build Site")]
        public static void Build()
        {
            if (EditorApplication.isPlaying) { Debug.LogError("[BuildSite] leave play mode first"); return; }
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;

            var repo = Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));
            _site = SiteConfig.Load(Path.Combine(repo, "config", "site.yaml"));
            var sensors = SensorConfig.Load(Path.Combine(repo, "config", "sensors.yaml"), _site);
            var scenery = Path.Combine(Application.dataPath, "FestPulse", "Scenery");
            var osm = Read<Osm>(Path.Combine(scenery, "osm.yaml"));
            var decor = Read<Decor>(Path.Combine(scenery, "decor.yaml"));

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            Materials();
            Lighting();
            var world = new GameObject("World").transform;
            Ground(world, osm);
            Areas();
            var mainStage = Stages(world);
            Fences(world);
            Surroundings(world, osm, decor);
            var cameras = Cameras(world, sensors);
            var crowd = Crowd(mainStage);
            Drones(mainStage, sensors);
            LiveDemo(crowd, mainStage, sensors);
            Medics(crowd, mainStage);
            Overview(mainStage);
            Presenter(crowd);
            EditorSceneManager.SaveScene(scene, ScenePath);
            AssetDatabase.SaveAssets();
            Debug.Log($"[BuildSite] {ScenePath}: {_site.Zones.Count} zones, {_site.RestrictedAreas.Count} restricted areas, {cameras} cameras");
        }

        static T Read<T>(string path) => new DeserializerBuilder()
            .WithNamingConvention(UnderscoredNamingConvention.Instance).Build()
            .Deserialize<T>(File.ReadAllText(path));

        static Vector2 V(float[] p) => new Vector2(p[0], p[1]);
        static Vector2 V(double[] p) => new Vector2((float)p[0], (float)p[1]);
        static Vector2[] V(IEnumerable<float[]> p) => p.Select(V).ToArray();
        static Vector2[] V(IEnumerable<double[]> p) => p.Select(V).ToArray();
        static Vector3 G(Vector2 p, float height = 0f) => new Vector3(p.x, height, p.y);  // site ground to Unity
        static bool Inside(Vector2 p) => _site.ZoneAt(p.x, p.y) != null;

        static void Materials()
        {
            var earth = SiteMaterials.Noise("Earth", new Color(0.36f, 0.27f, 0.18f), new Color(0.55f, 0.44f, 0.30f), 1, 6);
            var grass = SiteMaterials.Noise("DryGrass", new Color(0.37f, 0.36f, 0.18f), new Color(0.51f, 0.45f, 0.25f), 2, 5);
            var stone = SiteMaterials.Noise("Paving", new Color(0.52f, 0.51f, 0.49f), new Color(0.66f, 0.65f, 0.62f), 3, 16);
            _dirt = SiteMaterials.Lit("Dirt", Color.white, 0.03f, earth);
            _grass = SiteMaterials.Lit("DryGrass", Color.white, 0.03f, grass);
            _outside = SiteMaterials.Lit("Outside", new Color(0.72f, 0.74f, 0.62f), 0.03f, grass);
            _paving = SiteMaterials.Lit("Paving", Color.white, 0.15f, stone);
            _asphalt = SiteMaterials.Lit("Asphalt", new Color(0.35f, 0.35f, 0.36f), 0.2f, stone);
            _sea = SiteMaterials.Lit("Sea", new Color(0.03f, 0.16f, 0.24f), 0.9f);
            _fence = SiteMaterials.Lit("Fence", new Color(0.06f, 0.07f, 0.08f), 0.2f);
            _barrier = SiteMaterials.Lit("Barrier", new Color(0.62f, 0.64f, 0.67f), 0.5f, null, 0.8f);
            _steel = SiteMaterials.Lit("Truss", new Color(0.55f, 0.57f, 0.6f), 0.55f, null, 0.9f);
            _wood = SiteMaterials.Lit("Wood", new Color(0.28f, 0.17f, 0.09f), 0.2f);
            _white = SiteMaterials.Lit("White", new Color(0.85f, 0.85f, 0.83f), 0.25f);
            _red = SiteMaterials.Lit("Red", new Color(0.62f, 0.05f, 0.08f), 0.3f);
            _yellow = SiteMaterials.Lit("Yellow", new Color(0.9f, 0.66f, 0.05f), 0.3f);
            _blue = SiteMaterials.Lit("Blue", new Color(0.04f, 0.22f, 0.62f), 0.3f);
            _dark = SiteMaterials.Lit("DarkGrey", new Color(0.12f, 0.12f, 0.13f), 0.2f);
            _plaster = SiteMaterials.Lit("Plaster", new Color(0.66f, 0.58f, 0.49f), 0.1f);
        }

        // The festival runs mostly at night, so the site is half dark: moonlight, a soft ambient
        // fill, the stage's coloured wash and a fixed exposure. No light casts shadows: by day the
        // detector took long standing shadows for people lying down. Drone cameras see with an
        // infrared look (brighter and grey), through a volume on a layer only they include.
        const float NightExposure = 3.8f;  // EV100
        const float InfraredExposure = 3f;
        const int InfraredLayer = 4;       // built-in "Water" layer, unused by the scene otherwise

        static void Lighting()
        {
            Directional("Moon", 0.3f, new Color(0.6f, 0.7f, 1f), Quaternion.Euler(46f, 235f, 0f));
            Directional("Fill Light", 25f, new Color(0.82f, 0.86f, 1f), Quaternion.Euler(40f, 198f, 0f));
            Directional("Stage Wash", 14f, new Color(0.9f, 0.45f, 1f), Quaternion.Euler(30f, 18f, 0f));

            var volume = new GameObject("Sky and Fog Volume").AddComponent<Volume>();
            volume.isGlobal = true;
            volume.sharedProfile = AssetDatabase.LoadAssetAtPath<VolumeProfile>("Assets/Settings/SkyandFogSettingsProfile.asset");

            var night = Profile("NightExposure");
            Fixed(night, NightExposure);
            GlobalVolume("Night Volume", night, 10f, 0);

            var infrared = Profile("Infrared");
            Fixed(infrared, InfraredExposure);
            var grey = Component<ColorAdjustments>(infrared);
            grey.saturation.Override(-100f);
            EditorUtility.SetDirty(grey);
            GlobalVolume("Infrared Volume", infrared, 20f, InfraredLayer);
        }

        static VolumeProfile Profile(string name)
        {
            var path = $"Assets/FestPulse/Scenery/{name}.asset";
            var profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (profile != null) return profile;
            profile = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(profile, path);
            return profile;
        }

        static T Component<T>(VolumeProfile profile) where T : VolumeComponent
        {
            if (profile.TryGet<T>(out var component)) return component;
            component = profile.Add<T>();
            AssetDatabase.AddObjectToAsset(component, profile);
            return component;
        }

        static void Fixed(VolumeProfile profile, float ev)
        {
            var exposure = Component<Exposure>(profile);
            exposure.mode.Override(ExposureMode.Fixed);
            exposure.fixedExposure.Override(ev);
            EditorUtility.SetDirty(exposure);
        }

        static void GlobalVolume(string name, VolumeProfile profile, float priority, int layer)
        {
            var volume = new GameObject(name) { layer = layer }.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = priority;
            volume.sharedProfile = profile;
        }

        static void Directional(string name, float lux, Color color, Quaternion rotation)
        {
            var light = new GameObject(name).AddComponent<Light>();
            light.type = LightType.Directional;
            light.gameObject.AddComponent<HDAdditionalLightData>();
            light.intensity = lux;
            light.color = color;
            light.shadows = LightShadows.None;
            light.transform.rotation = rotation;
        }

        static void Ground(Transform world, Osm osm)
        {
            var b = new MeshBatch();
            b.Ground(_outside, new[] { new Vector2(-900, -900), new Vector2(-900, 1400), new Vector2(1700, 1400), new Vector2(1700, -900) }, -0.12f, 40f);
            var coast = V(osm.Coastline).ToList();
            coast.Add(coast[coast.Count - 1] + new Vector2(900, 0));
            coast.Add(coast[0] + new Vector2(900, 0));
            b.Ground(_sea, coast.ToArray(), -0.06f);
            b.Emit(world, "Surroundings", false);

            var outline = V(_site.Zones.First(z => z.Id == "grounds").Polygon);
            b.Ground(_dirt, outline, 0f);
            b.Emit(world, "Ground", true);

            foreach (var g in osm.Grass) b.Ground(_grass, V(g), 0.012f, 26f);
            // Where crowds stand the lawn is trampled to earth.
            foreach (var z in _site.Zones.Where(z => z.Stage != null)) b.Ground(_dirt, V(z.Polygon), 0.018f, 14f);
            foreach (var p in osm.Paths)
            {
                var line = V(p.Points);
                var inside = line.Count(Inside) * 2 > line.Length;
                b.Ribbon(inside ? _paving : _asphalt, line, p.Width, inside ? 0.03f : 0.022f);
            }
            foreach (var p in osm.Parking) b.Ground(_asphalt, V(p), 0.015f);
            b.Emit(world, "GrassAndPaths", false);
        }

        static void Areas()
        {
            var zones = new GameObject("Zones").transform;
            foreach (var z in _site.Zones) Marker(zones, z.Id, false, z.Polygon);
            var restricted = new GameObject("RestrictedAreas").transform;
            foreach (var a in _site.RestrictedAreas) Marker(restricted, a.Id, true, a.Polygon);
        }

        static void Marker(Transform parent, string id, bool restricted, List<double[]> polygon)
        {
            var marker = new GameObject(id).AddComponent<SiteAreaMarker>();
            marker.transform.SetParent(parent, false);
            marker.Id = id;
            marker.Restricted = restricted;
            marker.Polygon = V(polygon);
            var sum = Vector2.zero;
            foreach (var p in marker.Polygon) sum += p;
            marker.transform.position = G(sum / marker.Polygon.Length);
        }

        /// <summary>A stage's frame from its obstacle footprint in site.yaml (corners: back left, back right, front right, front left).</summary>
        static (Transform frame, float width, float z0, float z1) Frame(Transform world, SiteStage stage)
        {
            var corners = V(_site.Walkable.Obstacles.First(o => o.Id == "stage-" + stage.Id).Polygon);
            var forward = (corners[3] - corners[0]).normalized;
            var origin = V(stage.Position);
            var frame = new GameObject("stage-" + stage.Id).transform;
            frame.SetParent(world, false);
            frame.SetPositionAndRotation(G(origin), Quaternion.LookRotation(G(forward)));
            var z0 = Vector2.Dot(corners[0] - origin, forward);
            return (frame, Vector2.Distance(corners[0], corners[1]), z0, z0 + Vector2.Distance(corners[0], corners[3]));
        }

        static Transform Stages(Transform world)
        {
            var builder = new StageBuilder();
            Transform main = null;
            foreach (var stage in _site.Stages)
            {
                var (frame, width, z0, z1) = Frame(world, stage);
                if (stage.Id == "main")
                {
                    builder.Main(frame);
                    main = frame;
                }
                else builder.Simple(frame, width, z0, z1);
            }
            MainPit(main, builder);
            return main;
        }

        /// <summary>Barriers, front-of-house tower and delay towers of the main stage, in its frame.</summary>
        static void MainPit(Transform stage, StageBuilder builder)
        {
            var b = new MeshBatch();
            foreach (var s in new[] { -1f, 1f })
            {
                // Security pit, round the catwalk, the back of the Golden Circle and its side.
                Barrier(b, new Vector2(s * 5, 22), new Vector2(s * 45, 22));
                Barrier(b, new Vector2(s * 5, 22), new Vector2(s * 5, 53));
                Barrier(b, new Vector2(s * 5, 53), new Vector2(s * 3.6f, 57));
                Barrier(b, new Vector2(s * 3.6f, 57), new Vector2(0, 58.5f));
                Barrier(b, new Vector2(s * 8, 65), new Vector2(s * 45, 65));
                Barrier(b, new Vector2(s * 45, 22), new Vector2(s * 45, 61));
            }
            b.Emit(stage, "Barriers", true);

            // Front of house: mixing platform and a roof high above it, open toward the stage.
            foreach (var x in new[] { -4.6f, 4.6f })
                foreach (var z in new[] { 75.4f, 84.6f }) b.Truss(_steel, new Vector3(x, 0, z), 0.6f, 13);
            b.Box(_dark, new Vector3(0, 2, 80), new Vector3(10, 0.4f, 10));
            b.Box(_dark, new Vector3(0, 13.3f, 80), new Vector3(10.4f, 0.5f, 10.4f));
            b.Box(_fence, new Vector3(0, 4.4f, 84.8f), new Vector3(9.4f, 4.4f, 0.1f));
            b.Box(_dark, new Vector3(0, 2.7f, 77), new Vector3(6, 0.9f, 1.4f));
            b.Box(_white, new Vector3(0, 3.2f, 77), new Vector3(5.4f, 0.1f, 1), Quaternion.Euler(-12, 0, 0));
            Barrier(b, new Vector2(-6, 74.8f), new Vector2(6, 74.8f));
            Barrier(b, new Vector2(-6, 85.6f), new Vector2(6, 85.6f));
            Barrier(b, new Vector2(-6, 74.8f), new Vector2(-6, 85.6f));
            Barrier(b, new Vector2(6, 74.8f), new Vector2(6, 85.6f));

            foreach (var z in new[] { 100f, 140f })
                foreach (var x in new[] { -30f, 30f })
                {
                    b.Truss(_steel, new Vector3(x, 0, z), 1.6f, 15);
                    builder.LineArray(b, new Vector3(x - 1.3f, 14.5f, z + 0.9f), 8);
                    builder.LineArray(b, new Vector3(x + 1.3f, 14.5f, z + 0.9f), 8);
                    b.Box(_dark, new Vector3(x, 1, z), new Vector3(3, 2, 3));
                }
            b.Emit(stage, "FrontOfHouseAndDelayTowers", true);
        }

        /// <summary>A crowd barrier between two local (x, z) points.</summary>
        static void Barrier(MeshBatch b, Vector2 from, Vector2 to)
        {
            var length = Vector2.Distance(from, to);
            var n = Mathf.Max(1, Mathf.RoundToInt(length / 2.5f));
            for (int i = 0; i < n; i++)
            {
                Vector3 a = G(Vector2.Lerp(from, to, i / (float)n)), c = G(Vector2.Lerp(from, to, (i + 1f) / n));
                foreach (var h in new[] { 0.2f, 1.15f }) b.Beam(_barrier, a + Vector3.up * h, c + Vector3.up * h, 0.07f);
                for (float t = 0; t < 1f; t += 0.11f)
                {
                    var p = Vector3.Lerp(a, c, t);
                    b.Beam(_barrier, p + Vector3.up * 0.05f, p + Vector3.up * 1.15f, t == 0f ? 0.09f : 0.035f);
                }
            }
        }

        /// <summary>Opaque fence panels along a ground line, leaving out points `skip` accepts.</summary>
        static void Panels(MeshBatch b, Vector2 from, Vector2 to, float height, System.Func<Vector2, bool> skip = null)
        {
            var length = Vector2.Distance(from, to);
            var n = Mathf.Max(1, Mathf.CeilToInt(length / 2.5f));
            var turn = Quaternion.LookRotation(G(to - from));
            for (int i = 0; i < n; i++)
            {
                var mid = Vector2.Lerp(from, to, (i + 0.5f) / n);
                if (skip != null && skip(mid)) continue;
                b.Box(_fence, G(mid, height / 2f), new Vector3(0.08f, height - 0.1f, length / n - 0.12f), turn);
                b.Box(_steel, G(Vector2.Lerp(from, to, i / (float)n), height / 2f), new Vector3(0.1f, height, 0.1f), turn);
            }
        }

        static void Fences(Transform world)
        {
            var b = new MeshBatch();
            var gates = _site.Landmarks.Where(l => l.Id.StartsWith("gate-")).ToList();
            var outline = V(_site.Zones.First(z => z.Id == "grounds").Polygon);
            for (int i = 0; i < outline.Length; i++)
                Panels(b, outline[i], outline[(i + 1) % outline.Length], 2.4f,
                       p => gates.Any(g => Vector2.Distance(p, V(g.Point)) < 9f));
            b.Emit(world, "PerimeterFence", true);

            // The main stage barrier is built with its pit; the other stages' come from site.yaml.
            foreach (var fence in _site.Fences.Where(f => f.Kind == "barrier" && f.Id != "front-barrier-main"))
                for (int i = 0; i + 1 < fence.Points.Count; i++) Barrier(b, V(fence.Points[i]), V(fence.Points[i + 1]));
            b.Emit(world, "StageBarriers", true);

            foreach (var gate in gates)
            {
                var turn = Quaternion.Euler(0, (float)gate.Facing, 0);
                var at = G(V(gate.Point));
                var side = turn * Vector3.right * 8f;
                foreach (var s in new[] { -1f, 1f }) b.Truss(_steel, at + side * s, 1.4f, 7);
                b.Box(_dark, at + Vector3.up * 7.6f, new Vector3(17.4f, 1.8f, 1.4f), turn);
                b.Box(_yellow, at + Vector3.up * 7.6f + turn * Vector3.forward * 0.75f, new Vector3(16f, 1.2f, 0.1f), turn);
                b.Box(_yellow, at + Vector3.up * 7.6f - turn * Vector3.forward * 0.75f, new Vector3(16f, 1.2f, 0.1f), turn);
            }
            b.Emit(world, "Gates", true);

            foreach (var area in _site.RestrictedAreas.Where(a => !a.Id.StartsWith("foh")))
            {
                var p = V(area.Polygon);
                for (int i = 0; i < p.Length; i++)
                {
                    var a = p[i];
                    var c = p[(i + 1) % p.Length];
                    // One entrance, on the last edge.
                    Panels(b, a, c, 2.2f, i == p.Length - 1 ? m => Vector2.Distance(m, (a + c) / 2f) < 3f : (System.Func<Vector2, bool>)null);
                }
                if (area.Id.StartsWith("backstage"))
                {
                    var along = (p[1] - p[0]).normalized;
                    var inward = (p[3] - p[0]).normalized;
                    var turn = Quaternion.LookRotation(G(along));
                    var length = Vector2.Distance(p[0], p[1]);
                    for (float d = 8; d < length - 8; d += 9)
                        b.Box(d % 2 < 1 ? _white : _blue, G(p[0] + along * d + inward * 2.6f, 1.3f), new Vector3(2.4f, 2.6f, 6f), turn);
                }
                if (area.Id.StartsWith("drone-base"))
                {
                    var c = (p[0] + p[1] + p[2] + p[3]) / 4f;
                    var turn = Quaternion.LookRotation(G(p[3] - p[0]));
                    b.Box(_dark, G(c, 0.04f), new Vector3(8, 0.05f, 8), turn);
                    foreach (var x in new[] { -1.6f, 1.6f }) b.Box(_yellow, G(c, 0.08f) + turn * new Vector3(x, 0, 0), new Vector3(0.6f, 0.04f, 5), turn);
                    b.Box(_yellow, G(c, 0.08f), new Vector3(3.2f, 0.04f, 0.6f), turn);
                }
            }
            b.Emit(world, "RestrictedFencesAndProps", true);
        }

        static void Surroundings(Transform world, Osm osm, Decor decor)
        {
            var b = new MeshBatch();

            // VIP deck with tents.
            var vip = V(_site.Zones.First(z => z.Id == "vip").Polygon);
            b.Block(_wood, vip, 1.2f);
            var middle = vip.Aggregate(Vector2.zero, (s, p) => s + p) / vip.Length;
            for (int i = -2; i <= 2; i++) Tent(b, middle + (vip[3] - vip[0]).normalized * (i * 18f), 1.2f, 7f, _white);
            b.Emit(world, "Vip", true);

            foreach (var bar in decor.Bars) Stall(b, V(bar), bar[2], 12f, _red);
            var colours = new[] { _yellow, _blue, _red, _white };
            for (int i = 0; i < decor.FoodStalls.Count; i++)
                Stall(b, V(decor.FoodStalls[i]), decor.FoodStalls[i][2], 6f, colours[i % colours.Length]);
            b.Emit(world, "BarsAndFood", true);

            FerrisWheel(b, decor.FerrisWheel);
            foreach (var ride in decor.Rides)
            {
                b.Cylinder(_blue, G(V(ride)), 6f, 1f);
                b.Cylinder(_steel, G(V(ride), 1f), 0.4f, 5f);
                for (float r = 7f; r > 0.5f; r -= 1.2f) b.Cylinder(r % 2.4f < 1.2f ? _red : _white, G(V(ride), 6f + (7f - r) * 0.45f), r, 0.55f);
            }
            b.Emit(world, "AmusementPark", true);

            var park = decor.CarPark;
            var heading = Quaternion.Euler(0, park.HeadingDeg, 0);
            var rng = new System.Random(3);
            var paints = new[] { _white, _dark, _red, _blue, _barrier };
            for (int row = 0; row < park.Rows; row++)
                for (int col = 0; col < park.Columns; col++)
                {
                    if (rng.NextDouble() < 0.15) continue;
                    var at = G(V(park.Point)) + heading * new Vector3((col - park.Columns / 2f) * 2.9f, 0, (row - park.Rows / 2f) * 7.5f);
                    var paint = paints[rng.Next(paints.Length)];
                    b.Box(paint, at + Vector3.up * 0.65f, new Vector3(1.8f, 0.7f, 4.4f), heading);
                    b.Box(_dark, at + Vector3.up * 1.25f, new Vector3(1.65f, 0.55f, 2.3f), heading);
                }
            b.Emit(world, "CarPark", true);

            foreach (var line in osm.Rails)
            {
                var p = V(line);
                for (int i = 0; i + 1 < p.Length; i++)
                {
                    var d = (p[i + 1] - p[i]).normalized;
                    var side = new Vector2(-d.y, d.x) * 0.72f;
                    foreach (var s in new[] { -1f, 1f }) b.Beam(_dark, G(p[i] + side * s, 0.22f), G(p[i + 1] + side * s, 0.22f), 0.09f);
                    for (float t = 0; t < Vector2.Distance(p[i], p[i + 1]); t += 1.2f)
                        b.Box(_wood, G(p[i] + d * t, 0.08f), new Vector3(2.6f, 0.14f, 0.3f), Quaternion.LookRotation(G(d)));
                }
            }
            b.Emit(world, "Railway", false);

            var heights = new System.Random(7);
            foreach (var footprint in osm.Buildings)
            {
                var p = V(footprint);
                var c = p.Aggregate(Vector2.zero, (s, q) => s + q) / p.Length;
                var height = 3.5f + 3.5f * (float)heights.NextDouble();
                // Buildings OSM has where the festival puts stages and fenced areas are left out.
                var zone = _site.ZoneAt(c.x, c.y);
                if (zone != null && zone != "grounds") continue;
                if (_site.Walkable.Obstacles.Any(o => o.Contains(c.x, c.y)) || _site.RestrictedAreas.Any(a => a.Contains(c.x, c.y))) continue;
                b.Block(_plaster, p, height);
            }
            b.Emit(world, "Buildings", true);
        }

        static void Tent(MeshBatch b, Vector2 at, float floor, float size, Material roof)
        {
            var h = size / 2f - 0.2f;
            foreach (var x in new[] { -h, h })
                foreach (var z in new[] { -h, h }) b.Box(_steel, G(at, floor + 1.4f) + new Vector3(x, 0, z), new Vector3(0.12f, 2.8f, 0.12f));
            for (int i = 0; i < 4; i++)
                b.Box(roof, G(at, floor + 2.9f + i * 0.35f), new Vector3(size * (1f - i * 0.24f), 0.35f, size * (1f - i * 0.24f)));
        }

        static void Stall(MeshBatch b, Vector2 at, float heading, float width, Material awning)
        {
            var turn = Quaternion.Euler(0, heading, 0);
            var foot = G(at);
            b.Box(_wood, foot + turn * new Vector3(0, 0.55f, 1.6f), new Vector3(width, 1.1f, 0.6f), turn);
            b.Box(_dark, foot + turn * new Vector3(0, 1.6f, -1.6f), new Vector3(width, 3.2f, 0.3f), turn);
            b.Box(awning, foot + turn * new Vector3(0, 3.3f, 0.2f), new Vector3(width + 0.6f, 0.25f, 4.6f), turn);
            b.Box(awning, foot + turn * new Vector3(0, 3.8f, 1.9f), new Vector3(width + 0.6f, 0.9f, 0.2f), turn);
            foreach (var x in new[] { -width / 2f, width / 2f })
                b.Box(_steel, foot + turn * new Vector3(x, 1.6f, 1.8f), new Vector3(0.14f, 3.2f, 0.14f), turn);
        }

        static void FerrisWheel(MeshBatch b, Wheel wheel)
        {
            var turn = Quaternion.Euler(0, wheel.HeadingDeg, 0);
            var hub = G(V(wheel.Point), wheel.Radius + 3f);
            const int n = 24;
            Vector3 Rim(int i) => hub + turn * new Vector3(Mathf.Cos(i * 2 * Mathf.PI / n), Mathf.Sin(i * 2 * Mathf.PI / n), 0) * wheel.Radius;
            var colours = new[] { _red, _yellow, _blue, _white };
            for (int i = 0; i < n; i++)
            {
                b.Beam(_white, Rim(i), Rim(i + 1), 0.35f);
                if (i % 2 == 0) b.Beam(_steel, hub, Rim(i), 0.18f);
                b.Box(colours[i % colours.Length], Rim(i) - Vector3.up * 1.2f, new Vector3(1.8f, 1.6f, 1.6f), turn);
            }
            foreach (var z in new[] { -2.2f, 2.2f })
                foreach (var x in new[] { -9f, 9f })
                    b.Beam(_steel, G(V(wheel.Point)) + turn * new Vector3(x, 0, z), hub + turn * new Vector3(0, 0, z * 0.5f), 0.6f);
        }

        static int Cameras(Transform world, List<SensorConfig> sensors)
        {
            var root = new GameObject("FixedCameras").transform;
            var drones = new GameObject("DroneCameras").transform;
            var mounts = new MeshBatch();
            var count = 0;
            // A drone camera with a mount hovers there for the demo.
            foreach (var sensor in sensors.Where(s => s.Kind == "fixed" || s.Mount?.Position?.Length == 3))
            {
                var m = sensor.Mount;
                var position = SiteFrame.ToUnity(m.Position[0], m.Position[1], m.Position[2]);
                var rotation = Quaternion.Euler(-(float)m.PitchDeg, (float)m.HeadingDeg, 0);
                var camera = new GameObject(sensor.Id).AddComponent<Camera>();
                var data = camera.gameObject.AddComponent<HDAdditionalCameraData>();
                data.volumeLayerMask = sensor.Kind == "fixed" ? 1 : 1 | (1 << InfraredLayer);
                camera.transform.SetParent(sensor.Kind == "fixed" ? root : drones, false);
                camera.transform.SetPositionAndRotation(position, rotation);
                camera.fieldOfView = (float)sensor.VfovDeg;
                camera.farClipPlane = 1500f;
                camera.enabled = false;  // the recorder turns it on
                count++;
                if (sensor.Kind != "fixed") continue;

                // A pole just behind the camera, unless a tower already carries it.
                var x = (float)m.Position[0];
                var y = (float)m.Position[1];
                var carried = _site.Walkable.Obstacles.Any(o => o.Kind == "tower" &&
                    Vector2.Distance(new Vector2(x, y), V(o.Polygon).Aggregate(Vector2.zero, (s, p) => s + p) / o.Polygon.Count) < 8f);
                if (carried) continue;
                var back = Quaternion.Euler(0, (float)m.HeadingDeg, 0) * Vector3.back * 0.6f;
                var foot = new Vector3(position.x, 0, position.z) + back;
                mounts.Truss(_steel, foot, 0.5f, position.y + 0.2f);
                mounts.Beam(_steel, foot + Vector3.up * (position.y + 0.15f), position + Vector3.up * 0.15f + back * 0.3f, 0.1f);
            }
            mounts.Emit(world, "CameraPoles", true);
            return count;
        }

        /// <summary>
        /// The drones over the main stage. drone-t1 and the counting drones hover at their cameras
        /// (built in Cameras) and only get bodies; the patrol drones tour the stops of `flight` with
        /// their cameras; drone-t2 patrols over the back of the crowd with a camera looking toward the
        /// stage. None blocks a ray.
        /// </summary>
        static void Drones(Transform stage, List<SensorConfig> sensors)
        {
            var root = new GameObject("Drones").transform;
            var facingStage = stage.rotation * Quaternion.Euler(0, 180, 0);

            foreach (var tethered in sensors.Where(s => s.Kind == "tethered" && s.Mount != null))
            {
                var m = tethered.Mount;
                Drone(root, tethered.Drone, SiteFrame.ToUnity(m.Position[0], m.Position[1], m.Position[2]),
                      Quaternion.Euler(0, (float)m.HeadingDeg, 0));
            }
            foreach (var route in _site.Flight.PatrolRoutes) Tour(root, route, sensors.First(s => s.Drone == route.Drone));

            var sensor = sensors.First(s => s.Id == "drone-t2-rgb");
            var patrol = Drone(root, "drone-t2", stage.TransformPoint(0, 16, 58), facingStage);
            Loop(patrol, stage, new Vector2(20, 6), 2f, 0.6f);
            Carried(patrol, sensor).transform.localRotation = Quaternion.Euler(PatrolPitchDeg, 0, 0);
        }

        const float PatrolPitchDeg = 40f;  // below the horizon

        /// <summary>The camera a flying drone carries.</summary>
        static Camera Carried(DronePatrol drone, SensorConfig sensor)
        {
            var camera = new GameObject(sensor.Id).AddComponent<Camera>();
            camera.gameObject.AddComponent<HDAdditionalCameraData>().volumeLayerMask = 1 | (1 << InfraredLayer);
            camera.transform.SetParent(drone.transform, false);
            camera.fieldOfView = (float)sensor.VfovDeg;
            camera.farClipPlane = 1500f;
            camera.enabled = false;  // the recorder turns it on
            return camera;
        }

        static void Tour(Transform parent, PatrolRoute route, SensorConfig sensor)
        {
            var stops = route.Stops.Select(s => new TourStop
            {
                Position = SiteFrame.ToUnity(s.Position[0], s.Position[1], s.Position[2]),
                HeadingDeg = (float)s.HeadingDeg,
                PitchDeg = (float)s.PitchDeg,
            }).ToArray();
            var drone = Drone(parent, route.Drone, stops[0].Position, Quaternion.identity);
            drone.Stops = stops;
            drone.DwellSeconds = (float)route.DwellS;
            drone.Gimbal = Carried(drone, sensor).transform;
            drone.Aim(0f);
        }

        static void Loop(DronePatrol drone, Transform stage, Vector2 radii, float speed, float phase)
        {
            drone.Centre = drone.transform.position;
            drone.Radii = radii;
            drone.AxisYawDeg = stage.eulerAngles.y;
            drone.Speed = speed;
            drone.Phase = phase;
            drone.transform.position = drone.At(0f);
        }

        /// <summary>A quadcopter about 4 m across (large, to be seen from far) above `at`.</summary>
        static DronePatrol Drone(Transform parent, string name, Vector3 at, Quaternion heading)
        {
            var drone = new GameObject(name).AddComponent<DronePatrol>();
            drone.transform.SetParent(parent, false);
            drone.transform.SetPositionAndRotation(at, heading);
            drone.transform.localScale = Vector3.one * DroneScale;
            var red = SiteMaterials.Screen("DroneLightRed", new Color(1f, 0.08f, 0.05f));
            var green = SiteMaterials.Screen("DroneLightGreen", new Color(0.1f, 1f, 0.2f));

            var b = new MeshBatch();
            const float deck = 0.55f;  // height of the arms above the camera point
            b.Box(_white, new Vector3(0, deck, 0), new Vector3(0.6f, 0.2f, 0.8f));
            b.Box(_dark, new Vector3(0, deck + 0.14f, 0), new Vector3(0.36f, 0.1f, 0.44f));
            b.Box(_dark, new Vector3(0, deck - 0.18f, 0.22f), new Vector3(0.22f, 0.16f, 0.22f));  // gimbal
            foreach (var x in new[] { -0.28f, 0.28f }) b.Beam(_dark, new Vector3(x, deck - 0.25f, -0.35f), new Vector3(x, deck - 0.25f, 0.35f), 0.05f);
            var motors = new[] { new Vector3(-0.8f, deck, 0.8f), new Vector3(0.8f, deck, 0.8f), new Vector3(-0.8f, deck, -0.8f), new Vector3(0.8f, deck, -0.8f) };
            foreach (var m in motors)
            {
                b.Beam(_dark, new Vector3(0, deck, 0), m, 0.09f);
                b.Cylinder(_dark, m - Vector3.up * 0.06f, 0.1f, 0.18f);
                b.Box(m.z > 0 ? green : red, m - Vector3.up * 0.14f, new Vector3(0.34f, 0.16f, 0.34f));
            }
            Movable(b.Emit(drone.transform, "Body", false));

            drone.Rotors = motors.Select((m, i) =>
            {
                var rotor = new GameObject($"Rotor{i}").transform;
                rotor.SetParent(drone.transform, false);
                rotor.localPosition = m + Vector3.up * 0.15f;
                rotor.localRotation = Quaternion.Euler(0, 45f * i, 0);
                b.Box(_barrier, Vector3.zero, new Vector3(0.85f, 0.015f, 0.08f));
                b.Box(_barrier, Vector3.zero, new Vector3(0.08f, 0.015f, 0.85f));
                Movable(b.Emit(rotor, "Blades", false));
                return rotor;
            }).ToArray();
            return drone;
        }

        const float DroneScale = 1.7f;

        static void Movable(GameObject root)
        {
            foreach (var t in root.GetComponentsInChildren<Transform>()) t.gameObject.isStatic = false;
        }

        /// <summary>The demo crowd, between the main stage and front of house. A large crowd comes later.</summary>
        static CrowdSpawner Crowd(Transform stage)
        {
            const float origin = 74f;  // the spawner stands at front of house and looks back at the stage
            var spawner = new GameObject("Crowd").AddComponent<CrowdSpawner>();
            spawner.transform.SetPositionAndRotation(stage.TransformPoint(0, 0, origin),
                                                     stage.rotation * Quaternion.Euler(0, 180, 0));
            spawner.Count = 350;
            // Behind the sound tower, between the delay towers and clear of the ambulance's road.
            spawner.BackCount = 300;
            spawner.BackArea = Rect.MinMaxRect(-22, origin - 135, 28, origin - 92);
            spawner.MinSpacing = 0.75f;
            spawner.CrowdAreas = new[]  // local x, and distance from front of house toward the stage
            {
                Rect.MinMaxRect(-34, origin - 58, -6.5f, origin - 23.5f),
                Rect.MinMaxRect(6.5f, origin - 58, 34, origin - 23.5f),
                Rect.MinMaxRect(-22, origin - 73, 22, origin - 67),
            };
            spawner.WalkArea = Rect.MinMaxRect(-43, origin - 62, -35, origin - 26);
            spawner.FaceFocus = true;
            spawner.Focus = new Vector2(0, origin - 5);
            spawner.FacingSpreadDeg = 20f;
            spawner.Avatars = Avatars.Select(a => AssetDatabase.LoadAssetAtPath<GameObject>($"{Rocketbox}{a}/{a}.fbx")).ToArray();
            spawner.MaleController = AssetDatabase.LoadAssetAtPath<RuntimeAnimatorController>("Assets/FestPulse/Animation/Person_m.controller");
            spawner.FemaleController = AssetDatabase.LoadAssetAtPath<RuntimeAnimatorController>("Assets/FestPulse/Animation/Person_f.controller");
            if (spawner.Avatars.Any(a => a == null))
                Debug.LogError("[BuildSite] Rocketbox avatars are missing: run python sim/tools/fetch_rocketbox.py, then build again");
            return spawner;
        }

        // The pose the fall clip ends in, seen from where the person stood (their forward = +z):
        // the body's centre, and the compass angle from their forward to feet-to-head.
        static readonly Vector3 FallenCentre = new Vector3(0.25f, 0f, -0.89f);
        const float FallenHeadingDeg = 161f;
        static readonly Vector2 FightSpot = new Vector2(-18f, 40f);
        static readonly Vector2 PitSpot = new Vector2(10f, 46f);  // main stage frame, 10 m from the fall
        static readonly Vector2 FallSpot = new Vector2(9f, 56f);  // main stage frame: in the crowd, 21 m from cam-foh-1

        /// <summary>
        /// The scripted fall (key F) and the live recording of the demo cameras. The faller falls
        /// across the view of cam-foh-1 (a body lying along the line of sight is not detected), in a
        /// patch the crowd leaves free toward that camera.
        /// </summary>
        static void LiveDemo(CrowdSpawner crowd, Transform stage, List<SensorConfig> sensors)
        {
            var frontOfHouse = sensors.First(s => s.Id == "cam-foh-1").Mount.Position;
            var spot = stage.TransformPoint(FallSpot.x, 0f, FallSpot.y);
            var toViewer = SiteFrame.ToUnity(frontOfHouse[0], frontOfHouse[1]) - spot;
            toViewer.y = 0f;
            toViewer.Normalize();
            var head = Vector3.Cross(Vector3.up, toViewer);
            var facing = Quaternion.Euler(0f, Mathf.Atan2(head.x, head.z) * Mathf.Rad2Deg - FallenHeadingDeg, 0f);

            var local = crowd.transform;
            var stand = local.InverseTransformPoint(spot - facing * FallenCentre);
            var centre = local.InverseTransformPoint(spot);
            var viewer = local.InverseTransformDirection(toViewer);
            crowd.HasFaller = true;
            crowd.FallerAvatar = System.Array.IndexOf(Avatars, "Male_Adult_01");
            crowd.FallerStand = new Vector2(stand.x, stand.z);
            crowd.FallerYawDeg = (Quaternion.Inverse(local.rotation) * facing).eulerAngles.y;
            crowd.ClearCentre = new Vector2(centre.x, centre.z);
            crowd.ClearToViewer = new Vector2(viewer.x, viewer.z).normalized;

            // The moshpit: in the view of drone-t1 and well clear of the fall spot, so a fallen
            // person is never inside the pit.
            var pit = crowd.transform.InverseTransformPoint(stage.TransformPoint(PitSpot.x, 0f, PitSpot.y));
            crowd.MosherCount = 12;
            crowd.PitCentre = new Vector2(pit.x, pit.z);

            var live = new GameObject("LiveDemo");
            live.AddComponent<FallScenario>().Crowd = crowd;
            var moshpit = live.AddComponent<Moshpit>();
            moshpit.Crowd = crowd;
            var recorder = live.AddComponent<EpisodeRecorder>();
            recorder.Pit = moshpit;

            // The fight: in the other half of the crowd. drone-t2 leaves its patrol and hovers
            // behind it, looking toward the stage as on patrol, so the fight is mid-picture.
            var brawl = crowd.transform.InverseTransformPoint(stage.TransformPoint(FightSpot.x, 0f, FightSpot.y));
            crowd.FighterCount = 3;
            crowd.FightCentre = new Vector2(brawl.x, brawl.z);
            var fight = live.AddComponent<Fight>();
            fight.Crowd = crowd;
            fight.Drone = GameObject.Find("drone-t2").GetComponent<DronePatrol>();
            const float height = 13f;
            fight.Station = stage.TransformPoint(FightSpot.x, height, FightSpot.y + height / Mathf.Tan(PatrolPitchDeg * Mathf.Deg2Rad));
            recorder.Brawl = fight;
            recorder.Live = true;
            recorder.TimeOfDay = "night";
            recorder.StageLights = true;
            recorder.Crowd = crowd;
            recorder.Zone = _site.ZoneAt(SiteFrame.ToSite(spot).x, SiteFrame.ToSite(spot).y);
            // The drone first: the control screen shows the first camera, and it is the one that sees the fall.
            recorder.Cameras = new[] { "drone-t1-rgb", "drone-t2-rgb" }.Select(id => new CaptureCamera
            {
                SensorId = id,
                Kind = sensors.First(s => s.Id == id).Kind == "free" ? "drone" : sensors.First(s => s.Id == id).Kind,
                Camera = GameObject.Find(id).GetComponent<Camera>(),
                ImageFps = (float)sensors.First(s => s.Id == id).Fps,
            }).ToList();
            if (AssetDatabase.LoadAssetAtPath<AnimationClip>(MixamoImport.FallClip) == null)
                Debug.LogError($"[BuildSite] {MixamoImport.FallClip} is missing: the fall will not play");
            if (AssetDatabase.LoadAssetAtPath<AnimationClip>(MixamoImport.PunchClip) == null)
                Debug.LogError($"[BuildSite] {MixamoImport.PunchClip} is missing: the fighters will not punch");
        }

        // Main stage frame: from the main gate, along the cross aisle between the Golden Circle and
        // the barrier behind it, to a few metres from the fall spot.
        static readonly Vector2[] AmbulanceRoute =
        {
            new Vector2(-110, 327), new Vector2(0, 170), new Vector2(52, 100),
            new Vector2(52, 63), new Vector2(44, 62.2f), new Vector2(13, 62.2f),
        };

        /// <summary>The ambulance waiting at the main gate (Ambulance drives it after the fall).</summary>
        static void Medics(CrowdSpawner crowd, Transform stage)
        {
            var ambulance = new GameObject("Ambulance").AddComponent<Ambulance>();
            ambulance.Crowd = crowd;
            ambulance.Route = AmbulanceRoute.Select(p => stage.TransformPoint(p.x, 0, p.y)).ToArray();
            var (position, heading) = ambulance.At(float.MaxValue);
            ambulance.transform.SetPositionAndRotation(position, heading);

            var b = new MeshBatch();
            var headlight = SiteMaterials.Screen("Headlight", new Color(1f, 0.95f, 0.8f));
            b.Box(_white, new Vector3(0, 1.65f, -0.7f), new Vector3(2.3f, 2.1f, 3.6f));   // box body
            b.Box(_white, new Vector3(0, 1.3f, 1.85f), new Vector3(2.2f, 1.4f, 1.5f));    // cab
            b.Box(_dark, new Vector3(0, 1.75f, 2.62f), new Vector3(2.0f, 0.55f, 0.05f));  // windscreen
            foreach (var x in new[] { -1.16f, 1.16f })
            {
                b.Box(_red, new Vector3(x, 1.25f, -0.7f), new Vector3(0.03f, 0.3f, 3.6f));
                b.Box(_red, new Vector3(x, 2.1f, -0.7f), new Vector3(0.04f, 0.8f, 0.25f));
                b.Box(_red, new Vector3(x, 2.1f, -0.7f), new Vector3(0.04f, 0.25f, 0.8f));
                foreach (var z in new[] { -1.7f, 1.7f }) b.Box(_dark, new Vector3(x * 0.94f, 0.42f, z), new Vector3(0.35f, 0.84f, 0.84f));
            }
            b.Box(_red, new Vector3(0, 2.72f, -0.7f), new Vector3(0.3f, 0.02f, 1.1f));     // roof cross
            b.Box(_red, new Vector3(0, 2.72f, -0.7f), new Vector3(1.1f, 0.02f, 0.3f));
            foreach (var x in new[] { -0.8f, 0.8f })
            {
                b.Box(headlight, new Vector3(x, 0.95f, 2.63f), new Vector3(0.35f, 0.22f, 0.05f));
                b.Box(_red, new Vector3(x, 0.95f, -2.52f), new Vector3(0.3f, 0.3f, 0.05f));
            }
            Movable(b.Emit(ambulance.transform, "Body", false));

            var blue = SiteMaterials.Screen("AmbulanceBlue", new Color(0.1f, 0.35f, 1f));
            Renderer[] Bar(string name, float x)
            {
                b.Box(blue, new Vector3(x, 2.18f, 1.6f), new Vector3(0.7f, 0.3f, 0.35f));    // over the cab
                b.Box(blue, new Vector3(x, 2.82f, -2.35f), new Vector3(0.5f, 0.22f, 0.25f)); // at the back
                var root = b.Emit(ambulance.transform, name, false);
                Movable(root);
                return root.GetComponentsInChildren<Renderer>();
            }
            ambulance.LightsLeft = Bar("LightsLeft", -0.6f);
            ambulance.LightsRight = Bar("LightsRight", 0.6f);
        }

        static void Overview(Transform stage)
        {
            var camera = new GameObject("Main Camera").AddComponent<Camera>();
            camera.tag = "MainCamera";
            camera.gameObject.AddComponent<HDAdditionalCameraData>();
            camera.gameObject.AddComponent<AudioListener>();
            camera.farClipPlane = 3000f;
            camera.transform.position = stage.TransformPoint(28, 34, 125);
            camera.transform.LookAt(stage.TransformPoint(0, 8, 15));
        }

        /// <summary>Lets the Game view camera jump between views and fly (PresenterCamera).</summary>
        static void Presenter(CrowdSpawner crowd)
        {
            var main = GameObject.Find("Main Camera").GetComponent<Camera>();
            // A second screen camera with the drones' infrared look, for their points of view.
            var infrared = new GameObject("Main Camera Infrared").AddComponent<Camera>();
            infrared.gameObject.AddComponent<HDAdditionalCameraData>().volumeLayerMask = 1 | (1 << InfraredLayer);
            infrared.farClipPlane = main.farClipPlane;
            infrared.transform.SetPositionAndRotation(main.transform.position, main.transform.rotation);
            infrared.enabled = false;

            var presenter = main.gameObject.AddComponent<PresenterCamera>();
            presenter.Normal = main;
            presenter.Infrared = infrared;
            var cameras = Object.FindObjectsByType<Camera>(FindObjectsSortMode.None);
            presenter.FixedDroneEye = cameras.First(c => c.name == "drone-t1-rgb");
            presenter.PatrolEye = cameras.First(c => c.name == "drone-t2-rgb");
            presenter.PatrolDrone = GameObject.Find("drone-t2").transform;
            presenter.Crowd = crowd;
            presenter.Ambulance = Object.FindFirstObjectByType<Ambulance>();
        }
    }
}
