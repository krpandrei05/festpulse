using System;

namespace FestPulse.Sim.Data
{
    /// <summary>
    /// Which label frames of a clip a camera keeps an image of. Labels are written for every frame;
    /// images at the camera's own rate (`fps` in config/sensors.yaml), else the episode's image_every.
    /// </summary>
    public static class ImageSchedule
    {
        /// <param name="cameraFps">Images per second; 0: no rate of its own.</param>
        public static int Every(float labelFps, float cameraFps, int episodeEvery) =>
            cameraFps > 0f ? Math.Max(1, (int)Math.Round(labelFps / cameraFps)) : episodeEvery;

        /// <summary>The camera's image_every in episode.json: only where it differs from the episode's.</summary>
        public static int? Override(int every, int episodeEvery) => every == episodeEvery ? (int?)null : every;
    }
}
