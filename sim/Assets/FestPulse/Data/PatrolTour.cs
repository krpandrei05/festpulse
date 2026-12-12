using System;
using System.Collections.Generic;
using UnityEngine;

namespace FestPulse.Sim.Data
{
    /// <summary>A place where a patrol drone holds still, in Unity world coordinates.</summary>
    [Serializable]
    public struct TourStop
    {
        public Vector3 Position;
        public float HeadingDeg;  // clockwise from north
        public float PitchDeg;    // of the camera; negative looks down
    }

    public struct TourPose
    {
        public Vector3 Position;
        public float HeadingDeg, PitchDeg;
        public bool Holding;  // at a stop: only then are the camera's images used
    }

    /// <summary>
    /// A loop over fixed stops (`flight.patrol_routes` of config/site.yaml): hold at a stop, fly
    /// straight to the next one, after the last back to the first.
    /// </summary>
    public static class PatrolTour
    {
        public static TourPose At(IReadOnlyList<TourStop> stops, float dwellS, float speed, float seconds)
        {
            float cycle = 0f;
            for (int i = 0; i < stops.Count; i++) cycle += dwellS + Leg(stops, i, speed);
            float t = Mathf.Repeat(seconds, cycle);
            for (int i = 0; ; i = (i + 1) % stops.Count)
            {
                var from = stops[i];
                float leg = Leg(stops, i, speed);
                if (t < dwellS) return new TourPose { Position = from.Position, HeadingDeg = from.HeadingDeg, PitchDeg = from.PitchDeg, Holding = true };
                t -= dwellS;
                if (t < leg)
                {
                    var to = stops[(i + 1) % stops.Count];
                    float f = t / leg;
                    return new TourPose
                    {
                        Position = Vector3.Lerp(from.Position, to.Position, f),
                        HeadingDeg = Mathf.LerpAngle(from.HeadingDeg, to.HeadingDeg, f),
                        PitchDeg = Mathf.Lerp(from.PitchDeg, to.PitchDeg, f),
                    };
                }
                t -= leg;
            }
        }

        static float Leg(IReadOnlyList<TourStop> stops, int i, float speed) =>
            Vector3.Distance(stops[i].Position, stops[(i + 1) % stops.Count].Position) / speed;
    }
}
