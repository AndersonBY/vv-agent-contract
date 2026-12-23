# Contract 46.0.1

The cross-repository installation test now pins uv-build 0.13.17 and its
distribution hashes. This matches the Python SDK's 0.13.x build requirement
for PAX source distributions. The previous 0.9.30 constraint prevented
the isolated build from resolving.

[Contract 46.0.0](release-46.0.0.md) defines the model request, usage and
context policies. This patch leaves those policies, fixtures, storage and
wire formats unchanged.
