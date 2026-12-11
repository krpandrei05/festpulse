# HDRP for the simulator, a separate URP project for the apps

The simulator is a Unity HDRP project in `sim/`, and the Control and Field apps are one Unity URP project in `apps/`. We need HDRP's physical lights and volumetric fog for realistic night scenes (stage smoke, light beams), but HDRP does not build for Android, and the apps never read the simulator anyway, so splitting the projects costs nothing in coupling.

## Considered Options

- **Everything in URP, one project.** Simpler for a first-time Unity user, but loses volumetric fog and physical lighting, which is the night realism the ML needs.

## Consequences

- HDRP is in maintenance mode in 2026 (stable, no new features). That is fine for a 48-hour build.
- The crowd's VAT shader is written in Shader Graph, because most free VAT shaders target the built-in pipeline or URP.
