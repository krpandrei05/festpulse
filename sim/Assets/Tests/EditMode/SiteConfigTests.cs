using System.Collections.Generic;
using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;
using YamlDotNet.Serialization;

namespace FestPulse.Sim.Tests
{
    // The C# twin of contracts/python/tests/test_site.py, on the same fixtures.
    public class SiteConfigTests
    {
        static string Repo => Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));
        static string Fixtures => Path.Combine(Repo, "contracts", "examples", "site");

        static SiteConfig Minimal() => SiteConfig.Load(Path.Combine(Fixtures, "minimal.yaml"));

        static Dictionary<object, object>[] Cases(string name)
        {
            var all = new DeserializerBuilder().Build().Deserialize<Dictionary<string, List<Dictionary<object, object>>>>(
                File.ReadAllText(Path.Combine(Fixtures, "queries.yaml")));
            return all[name].ToArray();
        }

        static double Number(object o) => double.Parse((string)o, System.Globalization.CultureInfo.InvariantCulture);

        static IEnumerable<string> Broken(string folder) =>
            Directory.GetFiles(Path.Combine(Fixtures, folder), "*.yaml").Select(Path.GetFileName);

        static string ExpectedMessage(string path) => File.ReadLines(path).First().Substring("# expect: ".Length);

        static IEnumerable<string> BrokenSites => Broken("invalid");
        static IEnumerable<string> BrokenSensorLists => Broken("invalid_sensors");

        [Test]
        public void AGroundPointBelongsToTheFirstZoneThatContainsIt()
        {
            var site = Minimal();
            foreach (var c in Cases("zone_at"))
            {
                var p = (List<object>)c["point"];
                var zone = c["zone"] as string;
                if (zone == "null") zone = null;
                Assert.AreEqual(zone, site.ZoneAt(Number(p[0]), Number(p[1])), $"point {p[0]}, {p[1]}");
            }
        }

        [Test]
        public void GpsPointsConvertToMetresFromTheOriginAndBack()
        {
            var site = Minimal();
            foreach (var c in Cases("geo"))
            {
                var xy = (List<object>)c["xy"];
                double lat = Number(c["lat"]), lon = Number(c["lon"]);
                var (x, y) = site.ToSite(lat, lon);
                Assert.AreEqual(Number(xy[0]), x, 0.01);
                Assert.AreEqual(Number(xy[1]), y, 0.01);
                var (backLat, backLon) = site.ToGeo(Number(xy[0]), Number(xy[1]));
                Assert.AreEqual(lat, backLat, 2e-7);
                Assert.AreEqual(lon, backLon, 2e-7);
            }
        }

        [TestCaseSource(nameof(BrokenSites))]
        public void ABrokenSiteIsRefusedAndTheMessageSaysWhy(string file)
        {
            var path = Path.Combine(Fixtures, "invalid", file);
            var error = Assert.Throws<SiteError>(() => SiteConfig.Load(path));
            StringAssert.Contains(ExpectedMessage(path), error.Message);
        }

        [Test]
        public void AFixedCameraHasAMountAndADroneCameraNamesItsDrone()
        {
            var sensors = SensorConfig.Load(Path.Combine(Fixtures, "sensors.yaml"), Minimal());
            Assert.AreEqual(2, sensors.Count);
            Assert.AreEqual("cam-foh-1", sensors[0].Id);
            CollectionAssert.AreEqual(new[] { 25.0, 45.0, 12.0 }, sensors[0].Mount.Position);
            Assert.AreEqual(180, sensors[0].Mount.HeadingDeg);
            Assert.AreEqual(-18, sensors[0].Mount.PitchDeg);
            Assert.AreEqual("drone-t1", sensors[1].Drone);
            Assert.IsNull(sensors[1].Mount);
        }

        [TestCaseSource(nameof(BrokenSensorLists))]
        public void ABrokenSensorListIsRefusedAndTheMessageSaysWhy(string file)
        {
            var site = Minimal();
            var path = Path.Combine(Fixtures, "invalid_sensors", file);
            var error = Assert.Throws<SiteError>(() => SensorConfig.Load(path, site));
            StringAssert.Contains(ExpectedMessage(path), error.Message);
        }

        [Test]
        public void TheFestivalFilesLoad()
        {
            var site = SiteConfig.Load(Path.Combine(Repo, "config", "site.yaml"));
            var cameras = SensorConfig.Load(Path.Combine(Repo, "config", "sensors.yaml"), site);
            Assert.AreEqual(18, cameras.Count);
            Assert.AreEqual("main-golden", site.ZoneAt(215, 265));
        }

        [Test]
        public void ASitePositionIsAUnityGroundPosition()
        {
            Assert.AreEqual(new Vector3(3f, 7f, 5f), SiteFrame.ToUnity(3, 5, 7));
        }
    }
}
