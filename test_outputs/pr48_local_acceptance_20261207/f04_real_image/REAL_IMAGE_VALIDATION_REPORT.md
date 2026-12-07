# V5 F04-P01 real-image validation

- Verdict: **PASS_WITH_UNRESOLVED_PHYSICAL_CURVE**
- Implementation commit: 3ab859fcece013ac3d5e51d396ea0daacb1e94db
- Original image SHA256: 11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73
- Image size: 460 × 365 px
- Plot box: (85, 51, 457, 327) (default detector parameters)
- Baseline tracks/statuses: 12 / {"CANDIDATE_REVIEW": 2, "REJECTED_WEAK_PATH": 3, "UNRESOLVED_FRAGMENT_PATH": 7}
- Current tracks/statuses: 4 / {"CANDIDATE_REVIEW": 3, "REJECTED_WEAK_PATH": 0, "UNRESOLVED_FRAGMENT_PATH": 1}
- PR #45 T1 baseline: 4 tracks / {"CANDIDATE_REVIEW": 2, "REJECTED_WEAK_PATH": 1, "UNRESOLVED_FRAGMENT_PATH": 1}
- Four physical curve identities mapped exactly once: True
- All four curves reached candidate review: False
- Per-curve status and source-point comparison vs PR #45:
  - red_solid: RECOVERED_CANDIDATE_REVIEW; PR45 CANDIDATE_REVIEW / 297 points; current CANDIDATE_REVIEW / 297 points
  - red_dashed: RECOVERED_CANDIDATE_REVIEW; PR45 CANDIDATE_REVIEW / 31 points; current CANDIDATE_REVIEW / 39 points
  - dark_gray_solid: IDENTIFIED_UNRESOLVED_FRAGMENT; PR45 REJECTED_WEAK_PATH / 52 points; current UNRESOLVED_FRAGMENT_PATH / 15 points
  - light_gray_dashed: RECOVERED_CANDIDATE_REVIEW; PR45 UNRESOLVED_FRAGMENT_PATH / 38 points; current CANDIDATE_REVIEW / 30 points
- Baseline legend ROI candidate points: 578
- Current legend ROI candidate points: 0
- Legend-region false candidates reduced to zero: True
- Track-count delta: -8
- Legend exclusion boxes: [[214, 209, 377, 245], [214, 236, 452, 268], [214, 259, 365, 295], [215, 286, 439, 318]]
- Legend exclusion diagnostics: {"candidates": [{"accepted": true, "box": [214, 209, 377, 245], "confidence": 0.956, "ocr_confidence": 0.988, "pixels_removed": 1250, "rejection_reason": null, "swatch": {"active_column_fraction": 1.0, "box": [217, 227, 248, 231], "confidence": 0.9299, "gap_pixels": 3.33, "side": "left"}, "text": "Modified Cu", "trigger_reason": "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"}, {"accepted": true, "box": [214, 236, 452, 268], "confidence": 0.9428, "ocr_confidence": 0.9629, "pixels_removed": 1597, "rejection_reason": null, "swatch": {"active_column_fraction": 0.6667, "box": [217, 253, 244, 256], "confidence": 0.9264, "gap_pixels": 3.0, "side": "left"}, "text": "Modified Cu with Zn", "trigger_reason": "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"}, {"accepted": true, "box": [214, 259, 365, 295], "confidence": 0.9573, "ocr_confidence": 0.9946, "pixels_removed": 1035, "rejection_reason": null, "swatch": {"active_column_fraction": 1.0, "box": [217, 277, 246, 281], "confidence": 0.9268, "gap_pixels": 3.33, "side": "left"}, "text": "-NormalCu", "trigger_reason": "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"}, {"accepted": true, "box": [215, 286, 439, 318], "confidence": 0.9023, "ocr_confidence": 0.9939, "pixels_removed": 1471, "rejection_reason": null, "swatch": {"active_column_fraction": 1.0, "box": [218, 303, 229, 305], "confidence": 0.8273, "gap_pixels": 7.33, "side": "left"}, "text": "-Normal Cuwith Zn", "trigger_reason": "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"}], "legend_exclusion_boxes": [[214, 209, 377, 245], [214, 236, 452, 268], [214, 259, 365, 295], [215, 286, 439, 318]], "min_ocr_confidence": 0.4, "ocr_error": null, "ocr_passes": [{"pass": "full_plot", "raw_row_count": 4}, {"band_plot_local": [39, 59], "pass": "horizontal_band_0", "raw_row_count": 0}, {"band_plot_local": [169, 184], "pass": "horizontal_band_1", "raw_row_count": 1}, {"band_plot_local": [194, 209], "pass": "horizontal_band_2", "raw_row_count": 1}, {"band_plot_local": [219, 234], "pass": "horizontal_band_3", "raw_row_count": 1}, {"band_plot_local": [244, 259], "pass": "horizontal_band_4", "raw_row_count": 1}], "ocr_preprocessing": "PLOT_CROP_GRAYSCALE_AUTOCONTRAST_3X_AND_ROW_BAND_OCR", "ocr_raw_text_rows": [{"box": [251.33, 215.0, 373.67, 238.33], "confidence": 0.98799, "pass": "full_plot", "text": "Modified Cu"}, {"box": [247.0, 241.0, 449.0, 262.67], "confidence": 0.96295, "pass": "full_plot", "text": "Modified Cu with Zn"}, {"box": [249.33, 265.67, 361.33, 288.67], "confidence": 0.99456, "pass": "full_plot", "text": "-NormalCu"}, {"box": [236.33, 291.33, 435.33, 313.0], "confidence": 0.99388, "pass": "full_plot", "text": "-Normal Cuwith Zn"}, {"box": [250.0, 213.0, 376.33, 241.0], "confidence": 0.98322, "pass": "horizontal_band_1", "text": "-Modified Cu"}, {"box": [253.0, 239.33, 451.0, 264.33], "confidence": 0.98579, "pass": "horizontal_band_2", "text": "Modified Cu with Zn"}, {"box": [240.0, 263.0, 363.67, 291.67], "confidence": 0.91894, "pass": "horizontal_band_3", "text": "—Normal Cu"}, {"box": [253.33, 289.33, 437.33, 314.67], "confidence": 0.97731, "pass": "horizontal_band_4", "text": "Normal Cu with Zn"}], "ocr_scale_factor": 3, "ocr_status": "OCR_COMPLETED_WITH_HORIZONTAL_BAND_PASSES", "ocr_text_rows": [{"box": [251.33, 215.0, 373.67, 238.33], "confidence": 0.988, "text": "Modified Cu"}, {"box": [247.0, 241.0, 449.0, 262.67], "confidence": 0.9629, "text": "Modified Cu with Zn"}, {"box": [249.33, 265.67, 361.33, 288.67], "confidence": 0.9946, "text": "-NormalCu"}, {"box": [236.33, 291.33, 435.33, 313.0], "confidence": 0.9939, "text": "-Normal Cuwith Zn"}], "pixels_removed_total": 5353, "reason": "PAIRED_TEXT_AND_SWATCH_EVIDENCE", "status": "LEGEND_EXCLUSION_DETECTED"}
- Source pixel integrity: {"generated_pixels": 0, "interpolated_pixels": 0, "node_disjoint": true, "status": "PASS"}

## Published outputs

- current_v5_output/01_original.png
- current_v5_output/02_candidate_mask.png
- current_v5_output/03_reconstructed_trajectories.png
- current_v5_output/04_all_series_overlay.png
- current_v5_output/05_legend_exclusion_overlay.png
- current_v5_output/all_series_digitized.csv
- current_v5_output/trajectory_inventory.csv
- current_v5_output/trajectory_diagnostics.json
- current_v5_output/index.html

Review candidates are hypotheses only, not accepted scientific curves.
