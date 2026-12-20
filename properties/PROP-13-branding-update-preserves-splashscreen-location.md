[← Property Catalogue Index](../property-catalog.md) · [← PROP-12](PROP-12-backup-restore-manifest-path-confinement.md) · [PROP-14 →](PROP-14-backup-creation-bounded-progress-corrupt-row.md)

# `PROP-13` — Branding Configuration Update Preserves Unexposed Fields (`SplashscreenLocation`)

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-05-P03 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-13
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: API DTO partial-update contract & configuration preservation
provenance:
  independent_origins:
    - RESEARCHER-05-P03 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 broadened invariant per critic-deepseek to all fields present on BrandingOptions that
    are omitted from BrandingOptionsDto (currently SplashscreenLocation) and noted the open
    product question around SplashscreenEnabled=false behavior.
source_evidence:
  - Jellyfin.Api/Controllers/ConfigurationController.cs :: UpdateBrandingConfiguration (POST /System/Configuration/Branding, L128-143)
  - MediaBrowser.Model/Branding/BrandingOptions.cs & Jellyfin.Api/Models/ConfigurationDtos/BrandingOptionsDto.cs
expectation: >
  When an administrator posts any valid BrandingOptionsDto to POST /System/Configuration/Branding,
  the exposed fields (LoginDisclaimer, CustomCss, SplashscreenEnabled) MUST update to match the
  request while ALL server-side BrandingOptions fields omitted from BrandingOptionsDto (specifically
  SplashscreenLocation) MUST be preserved verbatim across save and reload.
basis: documented
alternative: >
  A product could intentionally clear SplashscreenLocation when SplashscreenEnabled transitions to
  false; however, the current controller explicitly copies only the three DTO properties onto the
  existing BrandingOptions instance specifically to preserve SplashscreenLocation.
priority_and_reason: >
  High (6/6). Replacing BrandingOptions wholesale with a freshly instantiated DTO-mapped object
  would silently wipe custom splashscreen paths whenever an admin edits CustomCss or LoginDisclaimer.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Initialized ConfigurationController + IConfigurationManager with non-empty SplashscreenLocation
  persisted in branding configuration.
generator: >
  Generate arbitrary BrandingOptionsDto payloads (empty/long/Unicode LoginDisclaimer & CustomCss,
  SplashscreenEnabled in {true, false}) across varied existing SplashscreenLocation strings.
input_partitions:
  - "SplashscreenEnabled remains true while CustomCss/LoginDisclaimer change"
  - "SplashscreenEnabled toggles true -> false -> true (verify SplashscreenLocation survives round-trip)"
  - "Empty/null CustomCss and LoginDisclaimer updates"
trigger_evidence: >
  POST /System/Configuration/Branding returned 204 and SaveConfiguration("branding", ...) was called.
oracle: >
  Read persisted BrandingOptions directly from configuration store after POST:
  - Exposed fields MUST equal posted DTO values;
  - SplashscreenLocation (and any other non-DTO property) MUST equal pre-POST value verbatim.
smallest_plausible_counterexample: >
  (Hypothetical) Server has SplashscreenLocation="/config/splash.png". Admin posts CustomCss="body{}"
  -> controller constructs new BrandingOptions() from DTO -> SplashscreenLocation overwritten to "".
positive_control: >
  Mutant replacing existing BrandingOptions with `new BrandingOptions { ... }` from DTO must fail.
negative_control: >
  Mutating only the 3 DTO fields on loaded BrandingOptions preserves SplashscreenLocation; oracle accepts.
disconfirming_test: >
  Post 50 generated BrandingOptionsDto updates including SplashscreenEnabled=false and read back
  BrandingOptions from disk/configuration manager.
exclusion_criteria: >
  Exclude explicit splashscreen deletion endpoints (DELETE /Branding/Splashscreen).
reproduction: >
  Unit/integration test invoking POST /System/Configuration/Branding and inspecting persisted
  branding.xml / IConfigurationManager.GetConfiguration("branding").
results: []
review: pending
```
