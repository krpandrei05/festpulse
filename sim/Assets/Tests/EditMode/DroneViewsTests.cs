using System.Collections.Generic;
using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;

namespace FestPulse.Sim.Tests
{
    public class DroneViewsTests
    {
        static List<DroneView> Festival()
        {
            var config = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "config"));
            var site = SiteConfig.Load(Path.Combine(config, "site.yaml"));
            return DroneViews.From(site, SensorConfig.Load(Path.Combine(config, "sensors.yaml"), site));
        }

        [Test]
        public void TheFestivalHasSevenCountingViewsAndOneViewPerPatrolStop()
        {
            var views = Festival();
            Assert.AreEqual(7, views.Count(v => v.Kind == "tethered"));
            Assert.AreEqual(10, views.Count(v => v.Kind == "drone"));
            Assert.IsTrue(views.All(v => v.Width == 2560 && v.Height == 1440));
            Assert.IsTrue(views.Where(v => v.Kind == "tethered").All(v => v.Fps == 0.5f));
            Assert.IsTrue(views.Where(v => v.Kind == "drone").All(v => v.Fps == 5f));
        }

        [TestCase(215f, 265f, "drone-c1-rgb", "drone-p")]   // Golden Circle
        [TestCase(218f, 336f, "drone-c2-rgb", "drone-p3")]  // general crowd, west half
        [TestCase(305f, 366f, "drone-c7-rgb", "drone-p4")]  // and east half
        public void AnEventIsFilmedByTheCountingDroneAboveItAndAPatrolStopThatSeesIt(float x, float y, string counting, string patrol)
        {
            var spot = SiteFrame.ToUnity(x, y);
            var (above, beside) = DroneViews.For(Festival(), spot);
            Assert.AreEqual(counting, above.SensorId);
            StringAssert.StartsWith(patrol, beside.SensorId);
            Assert.IsTrue(above.Sees(spot), "counting");
            Assert.IsTrue(beside.Sees(spot), "patrol");
        }

        [Test]
        public void AViewDoesNotSeeWhatIsOutsideItsImage()
        {
            var view = Festival().First(v => v.SensorId == "drone-c1-rgb");
            Assert.IsFalse(view.Sees(SiteFrame.ToUnity(305, 366)));
        }
    }
}
