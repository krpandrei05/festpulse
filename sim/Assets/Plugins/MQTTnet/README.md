# MQTTnet 4.3.7 (vendored)

- Source: nuget.org, package `MQTTnet` 4.3.7.1207, `lib/netstandard2.1/MQTTnet.dll`. MIT licence.
- Why 4.x: MQTTnet 5.x targets only net8.0/net10.0, which Unity 6.3's Mono runtime cannot load. 4.3.7 is the last release with a netstandard2.1 build and has no extra dependencies.
- The same DLL goes into `apps/` for Control and Field.
- Smoke test: `Assets/Tests/EditMode/MqttSmokeTests.cs`.
