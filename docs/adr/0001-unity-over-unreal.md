# Unity 6 LTS over Unreal for the simulator

We build the simulator, and the Control and Field apps, in Unity 6 LTS rather than Unreal. Two people have ~48 hours and neither has used either engine, so iteration speed (C# reloads in seconds, no C++ compile), built-in Android builds, and one tool for the simulator and the apps outweigh Unreal's out-of-the-box night realism (Lumen, volumetric fog, Mass crowds, MetaHumans).

## Considered Options

- **Unreal 5.6+.** Better night lighting with no effort, and an official editor MCP. Rejected because Android packaging goes through Turnkey with conflicting NDK guidance (r27c vs 29) and reported 5.6.1 failures, Mass crowds need C++ for production use, and the editor plus Android toolchain is a long install the day before the build.
- **Synthetic-data tooling was not a tie-breaker.** Unity Perception is discontinued (its README says Unity no longer supports it), and Unreal's labelling plugins are mostly commercial. We write our own label export in either engine.

## Consequences

- ML realism comes from the training recipe, not the engine: synthetic frames mixed with real data (VisDrone, including night; HIT-UAV or LLVIP for thermal), domain randomization, and realistic people models.
- On Fri 11 Dec evening the first rendered frame goes through a pretrained `yolo11n`. If recall is poor we change characters and randomization; switching engines after that point is not an option.
