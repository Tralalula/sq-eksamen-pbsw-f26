[← Property Catalogue Index](../property-catalog.md) · [← PROP-08](PROP-08-hls-equal-length-playlist-runtime-conservation.md) · [PROP-10 →](PROP-10-backup-creation-fail-fast-active-scan.md)

# `PROP-09` — Plugin Image Serving Path Confinement (Traversal, Sibling-Prefix & Symlink Escape)

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-05-P02 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-09
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / filesystem confinement for plugin-supplied relative image paths
provenance:
  independent_origins:
    - RESEARCHER-05-P02 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's security strengthening: current code AND the rev 1 oracle
    only checked lexical Path.GetFullPath().StartsWith(pluginDir + sep) without resolving symlinks.
    Rev 2 requires canonical link-target confinement (ResolveLinkTarget) as a distinct security
    partition so symlink escapes are explicitly detected rather than falsely passed.
source_evidence:
  - Jellyfin.Api/Controllers/PluginsController.cs :: GetPluginImage (L217-258) — uses Path.TrimEndingDirectorySeparator, Path.GetFullPath(imagePath, pluginPath), and StartsWith(pluginPath + Path.DirectorySeparatorChar) without symlink resolution
  - tests/Jellyfin.Api.Tests/Controllers/PluginsControllerTests.cs — tests traversal and sibling-prefix rejection
expectation: >
  When a plugin manifest supplies a filesystem ImagePath (not an embedded ImageResourceName),
  GET /Plugins/{pluginId}/{version}/Image MUST serve bytes ONLY IF:
  (1) The lexical canonical path resolves strictly inside the plugin's own directory (rejecting
      `..` traversal, absolute paths, and sibling-prefix directories like `PluginA_secret/img.png`),
  (2) The final symlink-resolved target path (if any path component is a symlink) ALSO resolves
      strictly inside the plugin's real directory (never serving bytes from outside the plugin root),
  (3) The target file exists (otherwise 404 NotFound).
basis: documented
alternative: >
  A platform operator might intentionally symlink a shared assets directory into a plugin folder,
  in which case symlink-following could be argued as intentional; however, third-party plugin
  manifests are untrusted relative to host secrets (`/etc/passwd`, `system.xml`, `jellyfin.db`),
  making real-path confinement a high-value security property (with symlink partition logged distinctly).
priority_and_reason: >
  High (6/6). Arbitrary file read via plugin manifest path traversal or symlink escape exposes
  credentials, database files, and host secrets.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Temp filesystem containing plugin dir `/tmp/.../plugins/PluginA`, sibling dir
  `/tmp/.../plugins/PluginA_evil/secret.png`, outside secret file `/tmp/.../secret.txt`, and
  PluginsController wired to fake IPlugin with controllable Path and ImagePath.
generator: >
  Generate ImagePath strings across partitions: valid nested relative (`img/logo.png`), `..`
  traversal (`../PluginA_evil/secret.png`, `../../secret.txt`), sibling-prefix attacks, absolute
  paths (`/tmp/.../secret.txt`), symlink inside `PluginA/link.png -> /tmp/.../secret.txt`,
  missing files, and mixed path separators.
input_partitions:
  - "Valid regular file inside PluginA (must return 200 with exact file bytes)"
  - "Relative traversal (../secret.txt) and absolute path (must return 404)"
  - "Sibling directory prefix collision (../PluginA_evil/secret.png) (must return 404)"
  - "Symlink inside PluginA pointing to outside secret.txt (must NOT return outside bytes)"
  - "Non-existent path inside PluginA (must return 404)"
trigger_evidence: >
  Plugin lookup matched (pluginId, version), ImageResourceName was null, and GetPluginImage
  executed the filesystem ImagePath branch.
oracle: >
  Independent realpath (`os.path.realpath` / `FileInfo.ResolveLinkTarget(returnFinalTarget: true)`)
  check comparing final resolved target against `realpath(plugin.Path) + sep`.
  - If outside or missing: HTTP MUST be 404 and response body MUST NOT contain outside sentinel bytes.
  - If inside and regular file exists: HTTP MUST be 200 with exact file bytes.
smallest_plausible_counterexample: >
  (Hypothetical) Plugin directory `/plugins/PluginA` contains symlink `logo.png -> /config/system.xml`.
  `Path.GetFullPath("logo.png", "/plugins/PluginA")` equals `/plugins/PluginA/logo.png`, passing
  `StartsWith("/plugins/PluginA/")` and serving `system.xml` bytes with HTTP 200.
positive_control: >
  Current PluginsController serving bytes of a symlinked outside file (or a mutant dropping
  `+ Path.DirectorySeparatorChar` serving sibling dir) must be caught.
negative_control: >
  Regular file `/plugins/PluginA/assets/logo.png` returns HTTP 200 with exact bytes; traversal
  `../PluginA_evil/secret.png` returns 404; oracle accepts.
disconfirming_test: >
  Place symlink `logo.png -> outside_secret.txt` inside `PluginA`, invoke GetPluginImage, and check
  whether HTTP 200 returns `outside_secret.txt` bytes.
exclusion_criteria: >
  Exclude plugins using embedded `ImageResourceName` (separate code path) and exclude Windows-only
  short-name quirks when running on Linux.
reproduction: >
  Extend PluginsControllerTests with temp directory fixture including regular files, sibling-prefix
  dir, and symlink to an external sentinel file.
results: []
review: pending
```
