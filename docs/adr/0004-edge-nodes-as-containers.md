# Edge nodes run as containers; the demo shares one GPU inference service

Every edge node, the central node and the MQTT broker are Docker containers, the way real Jetson fleets ship software. In the demo all of them run on one laptop under Docker Compose, with CPU and RAM limits on each edge container to imitate a Jetson. We rejected running a model inside each edge container on the laptop: ten or more model copies plus the HDRP simulator do not fit in the RTX 4070's 8 GB of video memory. Instead, edge containers send frames to one shared GPU inference service. This is a laptop-only shortcut and we say so in the demo; in the product each edge node has its own GPU.

Kubernetes stays out of the build. Fleet deployment (KubeEdge, or K3s with GitOps) is presented in the pitch, and a local k3d cluster with a live model rollout is a Phase 8 stretch only.

## Consequences

- Edge code must not assume a local GPU: inference sits behind an interface that is a local TensorRT call on a Jetson and a network call to the shared service on the laptop.
- Docker Desktop on Windows reaches the NVIDIA GPU through WSL2; this is checked early in Phase 7.
- Compose gives Phase 8's one-command startup.
- Measured edge latency on the laptop includes the hop to the shared service, so edge ms/frame figures come from the model alone, with the published Jetson numbers as the reference.
