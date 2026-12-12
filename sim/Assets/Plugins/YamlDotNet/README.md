# YamlDotNet 18.1.0 (vendored)

- Source: nuget.org, package `YamlDotNet` 18.1.0, `lib/netstandard2.1/YamlDotNet.dll`. MIT licence (declared in the package's nuspec; https://github.com/aaubry/YamlDotNet).
- Why: the simulator reads the same `config/site.yaml` and `config/sensors.yaml` as the services; Unity has no YAML reader of its own.
- The same DLL goes into `apps/` for Control and Field.
- Used by: `Assets/FestPulse/Data/SiteConfig.cs`.
