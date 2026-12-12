using System.IO;
using System.Linq;
using FestPulse.Sim.Data;
using NUnit.Framework;
using UnityEngine;

namespace FestPulse.Sim.Tests
{
    public class PatrolTourTests
    {
        // Two stops 30 m apart, 15 s at each, 10 m/s between them: a 36 s loop.
        static readonly TourStop[] Stops =
        {
            new TourStop { Position = new Vector3(0, 80, 0), HeadingDeg = 350, PitchDeg = -60 },
            new TourStop { Position = new Vector3(30, 80, 0), HeadingDeg = 10, PitchDeg = -50 },
        };

        static TourPose At(float seconds) => PatrolTour.At(Stops, 15f, 10f, seconds);

        [TestCase(0f, 0f, 350f)]
        [TestCase(14.9f, 0f, 350f)]
        [TestCase(18f, 30f, 10f)]
        [TestCase(32.9f, 30f, 10f)]
        [TestCase(36f, 0f, 350f)]   // the loop starts again
        public void ItHoldsStillAtEachStop(float seconds, float x, float heading)
        {
            var pose = At(seconds);
            Assert.IsTrue(pose.Holding);
            Assert.AreEqual(x, pose.Position.x, 1e-3f);
            Assert.AreEqual(heading, Mathf.Repeat(pose.HeadingDeg, 360f), 1e-3f);
        }

        [Test]
        public void BetweenStopsItFliesAndTurnsTheShortWay()
        {
            var pose = At(16.5f);  // half way along the first leg
            Assert.IsFalse(pose.Holding);
            Assert.AreEqual(15f, pose.Position.x, 1e-3f);
            Assert.AreEqual(0f, Mathf.DeltaAngle(0f, pose.HeadingDeg), 1e-3f);
            Assert.AreEqual(-55f, pose.PitchDeg, 1e-3f);
        }

        [Test]
        public void TheLastLegReturnsToTheFirstStop()
        {
            var pose = At(34.5f);
            Assert.IsFalse(pose.Holding);
            Assert.AreEqual(15f, pose.Position.x, 1e-3f);
        }

        [Test]
        public void TheFestivalRoutesAreFourDronesWithStopsAt80Metres()
        {
            var repo = Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));
            var routes = SiteConfig.Load(Path.Combine(repo, "config", "site.yaml")).Flight.PatrolRoutes;
            CollectionAssert.AreEqual(new[] { "drone-p1", "drone-p2", "drone-p3", "drone-p4" }, routes.Select(r => r.Drone));
            foreach (var route in routes)
            {
                Assert.AreEqual(15, route.DwellS);
                Assert.GreaterOrEqual(route.Stops.Count, 2);
                Assert.IsTrue(route.Stops.All(s => s.Position[2] == 80 && s.PitchDeg == -60), route.Id);
            }
        }
    }
}
