# AUDIT_OVERLAY_IDENTITY.md

## How the overlay points map to original pixels

- Source image: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- SHA256 re-verified: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`, 460×365.
- The new audit image `IDENTITY_AUDIT_OVERLAY.png` starts from the **original source image** (not the prior `AUDIT_OVERLAY_AUTO.png`).
- For each of the four AUTO series, the audit image draws the tool's `pixel_points` (col,row) as lines and dots.
- Human audit colors are deliberately different from the tool's colors:
  - Series 1 -> blue
  - Series 2 -> green
  - Series 3 -> magenta
  - Series 4 -> cyan
- No extracted points were moved, resampled, or deleted; only color-coded rendering was added.
- The legend panel explicitly states that colors are human labels, not the tool's original display colors.

## Distinguishing tool output from human annotation

| Element | Meaning |
|---|---|
| Original image pixels | Unchanged source figure. |
| Blue/green/magenta/cyan lines/dots | Tool-extracted `pixel_points` for Series 1-4 (audit colors only). |
| Legend text | Human annotation used to map audit colors to series identities. |
| Gray plot-box rectangle | Human annotation of plot box `(85,51,457,327)`. |

This audit image is **not** a new digitization; it is a visual review aid.
