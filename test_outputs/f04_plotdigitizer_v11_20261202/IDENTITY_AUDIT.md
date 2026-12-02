# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit

This audit re-verifies the four AUTO series identities using only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold, or project-prior curve was used.

## Source re-verification

- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`
- Size: 460×365
- Plot box: `(85,51,457,327)`
- Artifacts: `IDENTITY_AUDIT_SOURCE_CHECK.png`, `IDENTITY_AUDIT_SOURCE_PROVENANCE_RECHECK.json`

## Target identities

1. Modified Cu — red solid
2. Modified Cu with Zn — red dashed
3. Normal Cu — gray solid
4. Normal Cu with Zn — gray dashed

## Important limitation
The tool exported `style` empty for all series and its CLI output described every series as `curve`. Therefore the tool did not explicitly label solid vs dashed in the exported metadata. Identity below is inferred from positions, colors, and the original figure's curve shapes.

## Per-series, per-segment findings

### Series 1 (#f99c9d) — target: Modified Cu (red solid)

| Segment | Status | Explanation | Confidence |
|---|---|---|---|
| x 0.944..0.663 (right) | **MATCH** | Follows top red curve from near upper-right; color/position consistent with Modified Cu (red solid). | MEDIUM |
| x 0.606..-0.304 (left/mid) | **MISMATCH** | Drops from ~+1.8 to ~-10.4 and follows lower red dashed region, not continuing the upper solid curve; cross-curve jump around x≈0.66. | MEDIUM |

### Series 2 (#808384) — target: Normal Cu (gray solid)

| Segment | Status | Explanation | Confidence |
|---|---|---|---|
| x 0.944..0.630 (right) | **MATCH** | Follows upper gray solid curve; dark-gray color and monotonic rise to plateau. | MEDIUM |
| x 0.606..0.469 (mid) | **MISMATCH** | Jumps down to ~-12.3 plateau, then continues lower gray region; not continuous with upper solid curve. | MEDIUM |
| x 0.429..-0.247 (left/mid) | **MATCH** | Follows lower gray dashed curve. | MEDIUM |

### Series 3 (#f87b7e) — target: Modified Cu with Zn (red dashed)

| Segment | Status | Explanation | Confidence |
|---|---|---|---|
| x 0.936..0.461 (right/mid) | **MATCH** | Follows upper red curve; color consistent with red series; likely solid Modified Cu, not red dashed in this segment. | MEDIUM |
| x 0.437..-0.255 (mid/left) | **UNCERTAIN** | Contains many small oscillations between ~+1.9 and ~-8; may include red dashed curve, text/legend ink, or spurious segments; not reliably a single physical curve. | LOW |

### Series 4 (#a4a4a4) — target: Normal Cu with Zn (gray dashed)

| Segment | Status | Explanation | Confidence |
|---|---|---|---|
| x 0.880..0.759 (right) | **MATCH** | Starts upper gray region; likely upper gray solid/dashed junction. | LOW |
| x 0.614..0.461 (mid) | **MATCH** | Plateau near +1.7..+2.0, consistent with upper gray solid curve. | MEDIUM |
| x 0.437..-0.247 (left/mid) | **MISMATCH** | Drops to ~-8..-14 and follows lower gray region, not continuous with upper plateau; cross-curve jump. | MEDIUM |

## Summary conclusions

- **Series 1 (red #f99c9d)**: starts as the upper red solid curve but then jumps to the lower red dashed region; not a continuous trace of one physical curve. Identity **MISMATCH** overall.
- **Series 2 (dark gray #808384)**: traces upper gray solid curve on the right, then jumps to lower gray region on the left; not a continuous trace of Normal Cu gray solid. Identity **MISMATCH** overall.
- **Series 3 (red #f87b7e)**: follows upper red curve on right/mid but contains a noisy/oscillatory segment that may mix dashed curve, legend text, and other ink; identity **UNCERTAIN/MISMATCH** overall.
- **Series 4 (light gray #a4a4a4)**: follows upper gray plateau on right/mid, then jumps to lower gray region on left; not a continuous trace of Normal Cu with Zn gray dashed. Identity **MISMATCH** overall.

## Gray solid vs gray dashed
The two gray series are color-binned separately, but **their identities as gray solid vs gray dashed cannot be reliably confirmed** because both contain cross-curve jumps and the tool did not export line-style metadata. Marked **UNCERTAIN**.

## Tool success vs physical curve tracking
- The tool **did** output four series (success as a raw extraction).
- It **did not** correctly trace four independent physical curves end-to-end: each series exhibits at least one cross-curve jump or missing long segment.

## Overlay mapping notes
See `AUDIT_OVERLAY_IDENTITY.md` and `IDENTITY_AUDIT_OVERLAY.png`. The overlay draws the tool's `pixel_points` in a new human-assigned color (blue/green/magenta/cyan) distinct from the tool's original colors (red/gray). Original extracted points were not moved or modified.
