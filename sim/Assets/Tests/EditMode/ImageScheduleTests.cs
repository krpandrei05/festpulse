using FestPulse.Sim.Data;
using Newtonsoft.Json;
using NUnit.Framework;

namespace FestPulse.Sim.Tests
{
    public class ImageScheduleTests
    {
        [TestCase(10f, 0.5f, 20)]
        [TestCase(10f, 5f, 2)]
        [TestCase(10f, 30f, 1)]  // never more than one image per label frame
        [TestCase(10f, 0f, 5)]   // no rate of its own: the episode's
        public void ACameraKeepsAnImageEveryNthLabelFrame(float labelFps, float cameraFps, int every)
        {
            Assert.AreEqual(every, ImageSchedule.Every(labelFps, cameraFps, 5));
        }

        [Test]
        public void OnlyACameraWithItsOwnRateSaysSoInTheEpisode()
        {
            Assert.IsNull(ImageSchedule.Override(2, 2));
            Assert.AreEqual(20, ImageSchedule.Override(20, 2));
            StringAssert.DoesNotContain("ImageEvery", JsonConvert.SerializeObject(new CameraInfo()));
            StringAssert.Contains("\"ImageEvery\":20", JsonConvert.SerializeObject(new CameraInfo { ImageEvery = 20 }));
        }
    }
}
