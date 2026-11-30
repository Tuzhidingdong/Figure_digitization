# Fetch / clone / inventory command log

Date of capture: 2026-11-30 (session date). All commands run from
`E:\Zinc_batters_datas\Figure_digitization` unless noted. PowerShell. The clone
stderr line from `git clone` appeared as a PowerShell `NativeCommandError`
(Progress "Cloning into ..." written to stderr); the clone itself succeeded —
verified by the `.git` directory and `rev-parse HEAD` below. No network error
occurred.

## 1. Reachability / HEAD check

```
git ls-remote https://github.com/Rimagination/thu-digitizer HEAD 2>&1
```
Output:
```
0700dfbd12b13aae681643786b383328833b0e1a        HEAD
```

## 2. Clone into isolated temp dir

```
$dest = "C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\thu_digitizer\thu-digitizer"
New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
git clone https://github.com/Rimagination/thu-digitizer $dest
```

## 3. Verify clone + record commit

```
git -C $dest rev-parse HEAD
git -C $dest log -1 --format='%H%n%ci%n%s'
```
Output:
```
0700dfbd12b13aae681643786b383328833b0e1a
0700dfbd12b13aae681643786b383328833b0e1a
2026-07-28 02:32:01 +0800
Add contour and paper gallery cases (#13)
```

```
git -C $dest show -s --format='%H%n%an <%ae>%n%ci%n%s' HEAD
```
Output:
```
0700dfbd12b13aae681643786b383328833b0e1a
Bai Chuan <57791834+Rimagination@users.noreply.github.com>
2026-07-28 02:32:01 +0800
Add contour and paper gallery cases (#13)
```

```
git -C $dest remote -v
```
Output:
```
origin  https://github.com/Rimagination/thu-digitizer (fetch)
origin  https://github.com/Rimagination/thu-digitizer (push)
```

```
git -C $dest branch --show-current
```
Output:
```
main
```

## 4. Repo state

```
git -C $dest status --short
git -C $dest submodule status
```
Output: (empty — clean worktree, no submodules)

```
git -C $dest ls-files | Measure-Object -Line
```
Output: `568` tracked files.

Top-level directory file counts:
```
.gitattributes: 1
.github: 1
.gitignore: 1
agents: 1
assets: 1
gallery: 458
LICENSE: 1
README.md: 1
references: 17
scripts: 85
SKILL.md: 1
```

## 5. Full tracked file inventory (`git ls-files`)

Recorded verbatim below (568 paths). Gallery case assets dominate; they were
inspected only for license/capability context and were NOT copied into our repo.

```
.gitattributes
.github/workflows/pages.yml
.gitignore
LICENSE
README.md
SKILL.md
agents/openai.yaml
assets/thu-digitizer-hero-handdrawn-white.png
gallery/.nojekyll
gallery/ATTRIBUTION.md
gallery/README.md
gallery/assets/basics/bar-horizontal/data.csv
gallery/assets/basics/bar-horizontal/original.png
gallery/assets/basics/bar-horizontal/overlay.png
gallery/assets/basics/bar-horizontal/recreated.png
gallery/assets/basics/bar-horizontal/report.json
gallery/assets/basics/bar-percent-stacked/data.csv
gallery/assets/basics/bar-percent-stacked/original.png
gallery/assets/basics/bar-percent-stacked/overlay.png
gallery/assets/basics/bar-percent-stacked/recreated.png
gallery/assets/basics/bar-percent-stacked/report.json
gallery/assets/basics/bar-stacked/data.csv
gallery/assets/basics/bar-stacked/original.png
gallery/assets/basics/bar-stacked/overlay.png
gallery/assets/basics/bar-stacked/recreated.png
gallery/assets/basics/bar-stacked/report.json
gallery/assets/basics/bar/data.csv
gallery/assets/basics/bar/original.png
gallery/assets/basics/bar/overlay.png
gallery/assets/basics/bar/recreated.png
gallery/assets/basics/bar/report.json
gallery/assets/basics/boxplot-horizontal/data.csv
gallery/assets/basics/boxplot-horizontal/original.png
gallery/assets/basics/boxplot-horizontal/overlay.png
gallery/assets/basics/boxplot-horizontal/recreated.png
gallery/assets/basics/boxplot-horizontal/report.json
gallery/assets/basics/boxplot/data.csv
gallery/assets/basics/boxplot/original.png
gallery/assets/basics/boxplot/overlay.png
gallery/assets/basics/boxplot/recreated.png
gallery/assets/basics/boxplot/report.json
gallery/assets/basics/histogram/data.csv
gallery/assets/basics/histogram/original.png
gallery/assets/basics/histogram/overlay.png
gallery/assets/basics/histogram/recreated.png
gallery/assets/basics/histogram/report.json
gallery/assets/basics/line/data.csv
gallery/assets/basics/line/extraction-report.json
gallery/assets/basics/line/figure-spec.json
gallery/assets/basics/line/original.png
gallery/assets/basics/line/overlay.png
gallery/assets/basics/line/preflight-report.json
gallery/assets/basics/line/recreated.png
gallery/assets/basics/line/registered-output.csv
gallery/assets/basics/line/report.json
gallery/assets/basics/line/truth-validation.csv
gallery/assets/basics/scatter/data.csv
gallery/assets/basics/scatter/original.png
gallery/assets/basics/scatter/overlay.png
gallery/assets/basics/scatter/recreated.png
gallery/assets/basics/scatter/report.json
gallery/assets/cases/china-mining-gakedaban-dt-300m/README.md
gallery/assets/cases/china-mining-gakedaban-dt-300m/SOURCES.md
gallery/assets/cases/china-mining-gakedaban-dt-300m/coordinate-calibration.json
gallery/assets/cases/china-mining-gakedaban-dt-300m/coordinate-grid-anchors.csv
gallery/assets/cases/china-mining-gakedaban-dt-300m/data.csv
gallery/assets/cases/china-mining-gakedaban-dt-300m/evidence-summary.json
gallery/assets/cases/china-mining-gakedaban-dt-300m/manifest.json
gallery/assets/cases/china-mining-gakedaban-dt-300m/map-only-recreation.png
gallery/assets/cases/china-mining-gakedaban-dt-300m/map-only-semantic-overlay.png
gallery/assets/cases/china-mining-gakedaban-dt-300m/original.jpg
gallery/assets/cases/china-mining-gakedaban-dt-300m/overlay.png
gallery/assets/cases/china-mining-gakedaban-dt-300m/recreated.png
gallery/assets/cases/china-mining-gakedaban-dt-300m/report.json
gallery/assets/cases/china-mining-gakedaban-dt-300m/visible-contour-band-grid.npz
gallery/assets/cases/iris-scatter/original.png
gallery/assets/cases/iris-scatter/source-figure-code.R
gallery/assets/cases/kandahar-histogram/original.png
gallery/assets/cases/lootbox-boxplot/original.png
gallery/assets/cases/mozart-forest/original.png
gallery/assets/cases/mozart-forest/source-data.csv
gallery/assets/cases/mozart-forest/source-figure-code.R
gallery/assets/cases/nature-00142-fig3a/data.csv
gallery/assets/cases/nature-00142-fig3a/figure-spec.json
gallery/assets/cases/nature-00142-fig3a/original.png
gallery/assets/cases/nature-00142-fig3a/overlay.png
gallery/assets/cases/nature-00142-fig3a/preflight-report.json
gallery/assets/cases/nature-00142-fig3a/recreated.png
gallery/assets/cases/nature-00142-fig3a/report.json
gallery/assets/cases/nature-00142-fig4a/data.csv
gallery/assets/cases/nature-00142-fig4a/figure-spec.json
gallery/assets/cases/nature-00142-fig4a/original.png
gallery/assets/cases/nature-00142-fig4a/overlay.png
gallery/assets/cases/nature-00142-fig4a/preflight-report.json
gallery/assets/cases/nature-00142-fig4a/recreated.png
gallery/assets/cases/nature-00142-fig4a/report.json
gallery/assets/cases/nature-02571-fig1d/data.csv
gallery/assets/cases/nature-02571-fig1d/figure-spec.json
gallery/assets/cases/nature-02571-fig1d/original.png
gallery/assets/cases/nature-02571-fig1d/overlay.png
gallery/assets/cases/nature-02571-fig1d/preflight-report.json
gallery/assets/cases/nature-02571-fig1d/recreated.png
gallery/assets/cases/nature-02571-fig1d/report.json
gallery/assets/cases/nature-06199-fig1/data.csv
gallery/assets/cases/nature-06199-fig1/geometry.json
gallery/assets/cases/nature-06199-fig1/original.png
gallery/assets/cases/nature-06199-fig1/overlay.png
gallery/assets/cases/nature-06199-fig1/recreated.png
gallery/assets/cases/nature-06199-fig1/report.json
gallery/assets/cases/nature-09789-fig4a/data.csv
gallery/assets/cases/nature-09789-fig4a/geometry.json
gallery/assets/cases/nature-09789-fig4a/original.png
gallery/assets/cases/nature-09789-fig4a/overlay.png
gallery/assets/cases/nature-09789-fig4a/recreated.png
gallery/assets/cases/nature-09789-fig4a/report.json
gallery/assets/cases/nature-19006-fig2b/data-image-extracted.csv
gallery/assets/cases/nature-19006-fig2b/data.csv
gallery/assets/cases/nature-19006-fig2b/figure-spec.json
gallery/assets/cases/nature-19006-fig2b/lattice-candidate-report.json
gallery/assets/cases/nature-19006-fig2b/lattice-config.json
gallery/assets/cases/nature-19006-fig2b/lattice-geometry.csv
gallery/assets/cases/nature-19006-fig2b/original.png
gallery/assets/cases/nature-19006-fig2b/overlay.png
gallery/assets/cases/nature-19006-fig2b/preflight-report.json
gallery/assets/cases/nature-19006-fig2b/recreated.png
gallery/assets/cases/nature-19006-fig2b/report.json
gallery/assets/cases/nature-19006-fig2b/source-reference.csv
gallery/assets/cases/nature-19006-fig2b/source-validation.csv
gallery/assets/cases/nature-20563-fig6f/README.md
gallery/assets/cases/nature-20563-fig6f/SOURCES.md
gallery/assets/cases/nature-20563-fig6f/data.csv
gallery/assets/cases/nature-20563-fig6f/derived-direction-summary.csv
gallery/assets/cases/nature-20563-fig6f/figure-spec.json
gallery/assets/cases/nature-20563-fig6f/manifest.json
gallery/assets/cases/nature-20563-fig6f/measurement-source.png
gallery/assets/cases/nature-20563-fig6f/original.png
gallery/assets/cases/nature-20563-fig6f/overlay.png
gallery/assets/cases/nature-20563-fig6f/preflight-report.json
gallery/assets/cases/nature-20563-fig6f/recreated.png
gallery/assets/cases/nature-20563-fig6f/report.json
gallery/assets/cases/nature-20563-fig6f/source-validation-report.json
gallery/assets/cases/nature-20563-fig6f/source-validation.csv
gallery/assets/cases/nature-21043-fig6a/data-image-extracted.csv
gallery/assets/cases/nature-21043-fig6a/data.csv
gallery/assets/cases/nature-21043-fig6a/figure-spec.json
gallery/assets/cases/nature-21043-fig6a/original.png
gallery/assets/cases/nature-21043-fig6a/overlay.png
gallery/assets/cases/nature-21043-fig6a/preflight-report.json
gallery/assets/cases/nature-21043-fig6a/recreated.png
gallery/assets/cases/nature-21043-fig6a/report.json
gallery/assets/cases/nature-21043-fig6a/source-validation.json
gallery/assets/cases/nature-27341-fig1/data-image-extracted.csv
gallery/assets/cases/nature-27341-fig1/data.csv
gallery/assets/cases/nature-27341-fig1/figure-spec.json
gallery/assets/cases/nature-27341-fig1/lattice-candidate-report.json
gallery/assets/cases/nature-27341-fig1/lattice-config.json
gallery/assets/cases/nature-27341-fig1/original.png
gallery/assets/cases/nature-27341-fig1/overlay.png
gallery/assets/cases/nature-27341-fig1/preflight-report.json
gallery/assets/cases/nature-27341-fig1/recreated.png
gallery/assets/cases/nature-27341-fig1/report.json
gallery/assets/cases/nature-27341-fig1/source-validation.csv
gallery/assets/cases/nature-28348-fig6/data.csv
gallery/assets/cases/nature-28348-fig6/figure-spec.json
gallery/assets/cases/nature-28348-fig6/original.png
gallery/assets/cases/nature-28348-fig6/overlay.png
gallery/assets/cases/nature-28348-fig6/preflight-report.json
gallery/assets/cases/nature-28348-fig6/recreated.png
gallery/assets/cases/nature-28348-fig6/report.json
gallery/assets/cases/nature-28348-fig6/source-data.xlsx
gallery/assets/cases/nature-28348-fig6/source-validation.csv
gallery/assets/cases/nature-28348-fig7/data-image-extracted.csv
gallery/assets/cases/nature-28348-fig7/data.csv
gallery/assets/cases/nature-28348-fig7/figure-spec.json
gallery/assets/cases/nature-28348-fig7/lattice-candidate-report.json
gallery/assets/cases/nature-28348-fig7/lattice-config.json
gallery/assets/cases/nature-28348-fig7/lattice-geometry.csv
gallery/assets/cases/nature-28348-fig7/original.png
gallery/assets/cases/nature-28348-fig7/overlay.png
gallery/assets/cases/nature-28348-fig7/preflight-report.json
gallery/assets/cases/nature-28348-fig7/recreated.png
gallery/assets/cases/nature-28348-fig7/report.json
gallery/assets/cases/nature-28348-fig7/source-data.xlsx
gallery/assets/cases/nature-28348-fig7/source-validation.csv
gallery/assets/cases/nature-31408-fig2d/data.csv
gallery/assets/cases/nature-31408-fig2d/geometry.json
gallery/assets/cases/nature-31408-fig2d/original.png
gallery/assets/cases/nature-31408-fig2d/overlay.png
gallery/assets/cases/nature-31408-fig2d/recreated.png
gallery/assets/cases/nature-31408-fig2d/report.json
gallery/assets/cases/nature-36825-fig1b/README.md
gallery/assets/cases/nature-36825-fig1b/SOURCES.md
gallery/assets/cases/nature-36825-fig1b/candidate-data.csv
gallery/assets/cases/nature-36825-fig1b/candidate-report.json
gallery/assets/cases/nature-36825-fig1b/data.csv
gallery/assets/cases/nature-36825-fig1b/figure-spec.json
gallery/assets/cases/nature-36825-fig1b/measurement-source.png
gallery/assets/cases/nature-36825-fig1b/original.png
gallery/assets/cases/nature-36825-fig1b/overlay-full.png
gallery/assets/cases/nature-36825-fig1b/overlay.png
gallery/assets/cases/nature-36825-fig1b/preflight-report.json
gallery/assets/cases/nature-36825-fig1b/recreated.png
gallery/assets/cases/nature-36825-fig1b/report.json
gallery/assets/cases/nature-36825-fig1b/source-validation.json
gallery/assets/cases/nature-37200-fig8e/data.csv
gallery/assets/cases/nature-37200-fig8e/geometry.json
gallery/assets/cases/nature-37200-fig8e/original.png
gallery/assets/cases/nature-37200-fig8e/overlay.png
gallery/assets/cases/nature-37200-fig8e/recreated.png
gallery/assets/cases/nature-37200-fig8e/report.json
gallery/assets/cases/nature-40822-fig1f/README.md
gallery/assets/cases/nature-40822-fig1f/SOURCES.md
gallery/assets/cases/nature-40822-fig1f/atlas-donut.jpg
gallery/assets/cases/nature-40822-fig1f/candidate-data.csv
gallery/assets/cases/nature-40822-fig1f/candidate-report.json
gallery/assets/cases/nature-40822-fig1f/candidate_digitize_donut_case.py
gallery/assets/cases/nature-40822-fig1f/data.csv
gallery/assets/cases/nature-40822-fig1f/figure-spec.json
gallery/assets/cases/nature-40822-fig1f/labelled-donut-config.json
gallery/assets/cases/nature-40822-fig1f/measurement-source.png
gallery/assets/cases/nature-40822-fig1f/original.png
gallery/assets/cases/nature-40822-fig1f/overlay.png
gallery/assets/cases/nature-40822-fig1f/preflight-report.json
gallery/assets/cases/nature-40822-fig1f/recreated.png
gallery/assets/cases/nature-40822-fig1f/report.json
gallery/assets/cases/nature-40822-fig1f/sector-geometry.csv
gallery/assets/cases/nature-40822-fig1f/test_candidate_digitize_donut_case.py
gallery/assets/cases/nature-51329-fig5a/README.md
gallery/assets/cases/nature-51329-fig5a/SOURCES.md
gallery/assets/cases/nature-51329-fig5a/data.csv
gallery/assets/cases/nature-51329-fig5a/figure-spec.json
gallery/assets/cases/nature-51329-fig5a/manifest.json
gallery/assets/cases/nature-51329-fig5a/original.png
gallery/assets/cases/nature-51329-fig5a/overlay.png
gallery/assets/cases/nature-51329-fig5a/preflight-report.json
gallery/assets/cases/nature-51329-fig5a/probability-spots-visible.csv
gallery/assets/cases/nature-51329-fig5a/recreated.png
gallery/assets/cases/nature-51329-fig5a/region-spots-visible.csv
gallery/assets/cases/nature-51329-fig5a/report.json
gallery/assets/cases/nature-56055-fig3c/data.csv
gallery/assets/cases/nature-56055-fig3c/figure-spec-run-manifest.json
gallery/assets/cases/nature-56055-fig3c/figure-spec.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/rigid/configuration.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/rigid/data.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/rigid/evidence.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/rigid/overlay.png
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/rigid/report.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/spontaneous_curvature/configuration.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/spontaneous_curvature/data.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/spontaneous_curvature/evidence.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/spontaneous_curvature/overlay.png
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/spontaneous_curvature/report.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/surface_reconstruction/configuration.json
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/surface_reconstruction/data.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/surface_reconstruction/evidence.csv
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/surface_reconstruction/overlay.png
gallery/assets/cases/nature-56055-fig3c/marker-line-evidence/surface_reconstruction/report.json
gallery/assets/cases/nature-56055-fig3c/original.png
gallery/assets/cases/nature-56055-fig3c/overlay.png
gallery/assets/cases/nature-56055-fig3c/recreated.pdf
gallery/assets/cases/nature-56055-fig3c/recreated.png
gallery/assets/cases/nature-56055-fig3c/recreated.svg
gallery/assets/cases/nature-56055-fig3c/recreation-manifest.json
gallery/assets/cases/nature-56055-fig3c/recreation-spec.json
gallery/assets/cases/nature-56055-fig3c/report.json
gallery/assets/cases/nature-60895-fig4c/data.csv
gallery/assets/cases/nature-60895-fig4c/original.png
gallery/assets/cases/nature-60895-fig4c/overlay.png
gallery/assets/cases/nature-60895-fig4c/recreated.png
gallery/assets/cases/nature-60895-fig4c/report.json
gallery/assets/cases/nature-62086-fig5/data.csv
gallery/assets/cases/nature-62086-fig5/figure-spec.json
gallery/assets/cases/nature-62086-fig5/original.png
gallery/assets/cases/nature-62086-fig5/overlay.png
gallery/assets/cases/nature-62086-fig5/preflight-report.json
gallery/assets/cases/nature-62086-fig5/recreated.png
gallery/assets/cases/nature-62086-fig5/report.json
gallery/assets/cases/nature-62086-fig5/source-data.xlsx
gallery/assets/cases/nature-62086-fig5/source-validation.csv
gallery/assets/cases/nature-63143-fig3/README.md
gallery/assets/cases/nature-63143-fig3/data.csv
gallery/assets/cases/nature-63143-fig3/figure-spec.json
gallery/assets/cases/nature-63143-fig3/manifest.json
gallery/assets/cases/nature-63143-fig3/original.png
gallery/assets/cases/nature-63143-fig3/overlay.png
gallery/assets/cases/nature-63143-fig3/recreated.png
gallery/assets/cases/nature-63143-fig3/report.json
gallery/assets/cases/nature-63786-fig1c/data.csv
gallery/assets/cases/nature-63786-fig1c/figure-spec.json
gallery/assets/cases/nature-63786-fig1c/original.png
gallery/assets/cases/nature-63786-fig1c/overlay.png
gallery/assets/cases/nature-63786-fig1c/preflight-report.json
gallery/assets/cases/nature-63786-fig1c/recreated.png
gallery/assets/cases/nature-63786-fig1c/report.json
gallery/assets/cases/nature-67353-fig1/data.csv
gallery/assets/cases/nature-67353-fig1/figure-spec.json
gallery/assets/cases/nature-67353-fig1/original.png
gallery/assets/cases/nature-67353-fig1/overlay.png
gallery/assets/cases/nature-67353-fig1/preflight-report.json
gallery/assets/cases/nature-67353-fig1/recreated.png
gallery/assets/cases/nature-67353-fig1/report.json
gallery/assets/cases/nature-67353-fig1/source-data.xlsx
gallery/assets/cases/nature-67353-fig1/source-provenance.json
gallery/assets/cases/nature-67353-fig1/source-validation.csv
gallery/assets/cases/nature-70099-fig5e/data.csv
gallery/assets/cases/nature-70099-fig5e/geometry.json
gallery/assets/cases/nature-70099-fig5e/original.png
gallery/assets/cases/nature-70099-fig5e/overlay.png
gallery/assets/cases/nature-70099-fig5e/recreated.png
gallery/assets/cases/nature-70099-fig5e/report.json
gallery/assets/cases/nature-70284-fig8a/README.md
gallery/assets/cases/nature-70284-fig8a/SOURCES.md
gallery/assets/cases/nature-70284-fig8a/candidate-data.csv
gallery/assets/cases/nature-70284-fig8a/candidate-report.json
gallery/assets/cases/nature-70284-fig8a/data.csv
gallery/assets/cases/nature-70284-fig8a/figure-spec.json
gallery/assets/cases/nature-70284-fig8a/measurement-source.png
gallery/assets/cases/nature-70284-fig8a/original.png
gallery/assets/cases/nature-70284-fig8a/overlay-full.png
gallery/assets/cases/nature-70284-fig8a/overlay.png
gallery/assets/cases/nature-70284-fig8a/preflight-report.json
gallery/assets/cases/nature-70284-fig8a/recreated-full.png
gallery/assets/cases/nature-70284-fig8a/recreated.png
gallery/assets/cases/nature-70284-fig8a/report.json
gallery/assets/cases/nature-70284-fig8a/source-validation.json
gallery/assets/cases/nature-acth-spectrum/atlas-mass_spectrum.jpg
gallery/assets/cases/nature-acth-spectrum/atlas-peak_panel.jpg
gallery/assets/cases/nature-acth-spectrum/original.jpg
gallery/assets/cases/nature-acth-spectrum/reference-report.json
gallery/assets/cases/nature-autospill-flow/atlas-flow_cytometry.jpg
gallery/assets/cases/nature-autospill-flow/atlas-small_multiples.jpg
gallery/assets/cases/nature-autospill-flow/original.jpg
gallery/assets/cases/nature-autospill-flow/reference-report.json
gallery/assets/cases/nature-blood-forest/atlas-forest.jpg
gallery/assets/cases/nature-blood-forest/data.csv
gallery/assets/cases/nature-blood-forest/original.jpg
gallery/assets/cases/nature-blood-forest/overlay.png
gallery/assets/cases/nature-blood-forest/recreated.png
gallery/assets/cases/nature-blood-forest/report.json
gallery/assets/cases/nature-blood-forest/source-data.xlsx
gallery/assets/cases/nature-borneo-edge/atlas-histogram.jpg
gallery/assets/cases/nature-borneo-edge/atlas-scatter.jpg
gallery/assets/cases/nature-borneo-edge/data.csv
gallery/assets/cases/nature-borneo-edge/original.jpg
gallery/assets/cases/nature-borneo-edge/overlay.png
gallery/assets/cases/nature-borneo-edge/recreated.png
gallery/assets/cases/nature-borneo-edge/report.json
gallery/assets/cases/nature-borneo-edge/source-data.csv
gallery/assets/cases/nature-borneo-edge/source-data.xlsx
gallery/assets/cases/nature-economic-map/atlas-grid_map.jpg
gallery/assets/cases/nature-economic-map/atlas-raster_map.jpg
gallery/assets/cases/nature-economic-map/original.jpg
gallery/assets/cases/nature-economic-map/reference-report.json
gallery/assets/cases/nature-graphddp-ternary/atlas-bar.jpg
gallery/assets/cases/nature-graphddp-ternary/atlas-network.jpg
gallery/assets/cases/nature-graphddp-ternary/atlas-ternary.jpg
gallery/assets/cases/nature-graphddp-ternary/original.jpg
gallery/assets/cases/nature-graphddp-ternary/reference-report.json
gallery/assets/cases/nature-hypergraph-roc/atlas-network_inset.jpg
gallery/assets/cases/nature-hypergraph-roc/atlas-roc.jpg
gallery/assets/cases/nature-hypergraph-roc/original.jpg
gallery/assets/cases/nature-hypergraph-roc/reference-report.json
gallery/assets/cases/nature-kahlous-dose-response/curves.csv
gallery/assets/cases/nature-kahlous-dose-response/data-image-extracted.csv
gallery/assets/cases/nature-kahlous-dose-response/data.csv
gallery/assets/cases/nature-kahlous-dose-response/original.png
gallery/assets/cases/nature-kahlous-dose-response/overlay.png
gallery/assets/cases/nature-kahlous-dose-response/recreated.png
gallery/assets/cases/nature-kahlous-dose-response/report.json
gallery/assets/cases/nature-kahlous-dose-response/source-article.pdf
gallery/assets/cases/nature-kahlous-dose-response/source-data.xlsx
gallery/assets/cases/nature-kahlous-dose-response/source-validation.csv
gallery/assets/cases/nature-kahlous-dose-response/source-validation.png
gallery/assets/cases/nature-kahlous-dose-response/vector-inspection.json
gallery/assets/cases/nature-nagler-polar/atlas-microscopy.jpg
gallery/assets/cases/nature-nagler-polar/atlas-polar.jpg
gallery/assets/cases/nature-nagler-polar/atlas-raster_field.jpg
gallery/assets/cases/nature-nagler-polar/atlas-spectrum.jpg
gallery/assets/cases/nature-nagler-polar/original.jpg
gallery/assets/cases/nature-nagler-polar/reference-report.json
gallery/assets/cases/nature-nanopore-scatter/atlas-dense_scatter.jpg
gallery/assets/cases/nature-nanopore-scatter/atlas-signal.jpg
gallery/assets/cases/nature-nanopore-scatter/original.jpg
gallery/assets/cases/nature-nanopore-scatter/reference-report.json
gallery/assets/cases/nature-oatman-grouped-bar/data.csv
gallery/assets/cases/nature-oatman-grouped-bar/original.png
gallery/assets/cases/nature-oatman-grouped-bar/overlay.png
gallery/assets/cases/nature-oatman-grouped-bar/recreated.png
gallery/assets/cases/nature-oatman-grouped-bar/report.json
gallery/assets/cases/nature-oatman-grouped-bar/source-figure.png
gallery/assets/cases/nature-oatman-grouped-bar/vector-inspection.json
gallery/assets/cases/nature-oatman-grouped-bar/vector-reference.json
gallery/assets/cases/nature-oatman-grouped-bar/vector-validation.csv
gallery/assets/cases/nature-oatman-grouped-bar/vector-validation.png
gallery/assets/cases/nature-pamies-dots/bar-means.csv
gallery/assets/cases/nature-pamies-dots/bar-sd.csv
gallery/assets/cases/nature-pamies-dots/data.csv
gallery/assets/cases/nature-pamies-dots/figure-spec.json
gallery/assets/cases/nature-pamies-dots/original-hi.jpg
gallery/assets/cases/nature-pamies-dots/original.jpg
gallery/assets/cases/nature-pamies-dots/overlay.png
gallery/assets/cases/nature-pamies-dots/p-values.csv
gallery/assets/cases/nature-pamies-dots/preflight-report.json
gallery/assets/cases/nature-pamies-dots/recreated.png
gallery/assets/cases/nature-pamies-dots/report.json
gallery/assets/cases/nature-pamies-dots/scatter.csv
gallery/assets/cases/nature-phf6-survival/atlas-kaplan_meier.jpg
gallery/assets/cases/nature-phf6-survival/atlas-risk_table.jpg
gallery/assets/cases/nature-phf6-survival/original.jpg
gallery/assets/cases/nature-phf6-survival/reference-report.json
gallery/assets/cases/nature-protaide-boxplot/data.csv
gallery/assets/cases/nature-protaide-boxplot/original.png
gallery/assets/cases/nature-protaide-boxplot/overlay.png
gallery/assets/cases/nature-protaide-boxplot/recreated.png
gallery/assets/cases/nature-protaide-boxplot/report.json
gallery/assets/cases/nature-protaide-heatmap/atlas-heatmap.jpg
gallery/assets/cases/nature-protaide-heatmap/data.csv
gallery/assets/cases/nature-protaide-heatmap/original.png
gallery/assets/cases/nature-protaide-heatmap/overlay.png
gallery/assets/cases/nature-protaide-heatmap/recreated.png
gallery/assets/cases/nature-protaide-heatmap/report.json
gallery/assets/cases/nature-protaide-heatmap/source-data.xlsx
gallery/assets/cases/nature-protaide-heatmap/source-validation.csv
gallery/assets/cases/nature-protaide-heatmap/source-validation.png
gallery/assets/cases/nature-ribotie-multipanel/atlas-bar.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-boxplot.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-donut.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-histogram.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-marginal.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-scatter.jpg
gallery/assets/cases/nature-ribotie-multipanel/atlas-volcano.jpg
gallery/assets/cases/nature-ribotie-multipanel/data.csv
gallery/assets/cases/nature-ribotie-multipanel/original-panel-e.png
gallery/assets/cases/nature-ribotie-multipanel/original.jpg
gallery/assets/cases/nature-ribotie-multipanel/overlay.png
gallery/assets/cases/nature-ribotie-multipanel/recreated.png
gallery/assets/cases/nature-ribotie-multipanel/report.json
gallery/assets/cases/nature-ribotie-multipanel/source-data.xlsx
gallery/assets/cases/nature-sankey-flow/atlas-sankey.jpg
gallery/assets/cases/nature-sankey-flow/original.jpg
gallery/assets/cases/nature-sankey-flow/reference-report.json
gallery/assets/cases/nature-sarscov2-phylogeny/atlas-phylogeny.jpg
gallery/assets/cases/nature-sarscov2-phylogeny/atlas-point_map.jpg
gallery/assets/cases/nature-sarscov2-phylogeny/atlas-violin.jpg
gallery/assets/cases/nature-sarscov2-phylogeny/original.jpg
gallery/assets/cases/nature-sarscov2-phylogeny/reference-report.json
gallery/assets/cases/nature-spatial-treemap/atlas-dot_matrix.jpg
gallery/assets/cases/nature-spatial-treemap/atlas-spatial_map.jpg
gallery/assets/cases/nature-spatial-treemap/atlas-treemap.jpg
gallery/assets/cases/nature-spatial-treemap/original.jpg
gallery/assets/cases/nature-spatial-treemap/reference-report.json
gallery/assets/cases/nature-violin-heatmap/atlas-heatmap.jpg
gallery/assets/cases/nature-violin-heatmap/atlas-violin.jpg
gallery/assets/cases/nature-violin-heatmap/original.jpg
gallery/assets/cases/nature-violin-heatmap/reference-report.json
gallery/assets/cases/nature-xenopus-polar/atlas-errorbar.jpg
gallery/assets/cases/nature-xenopus-polar/atlas-polar_inset.jpg
gallery/assets/cases/nature-xenopus-polar/atlas-scatter.jpg
gallery/assets/cases/nature-xenopus-polar/atlas-waveform.jpg
gallery/assets/cases/nature-xenopus-polar/original.jpg
gallery/assets/cases/nature-xenopus-polar/reference-report.json
gallery/data/basics.json
gallery/data/cases.json
gallery/home.css
gallery/home.js
gallery/index.html
references/adaptive-execution.md
references/benchmark-suite.md
references/compact-scatter-extraction.md
references/labelled-pie-donut-extraction.md
references/marker-line-candidate.md
references/official-source-data-validation.md
references/original-pixel-lattice-composites.md
references/r-graph-gallery-benchmark.md
references/r-graph-gallery-manifest.json
references/report-and-evolution.md
references/research-quality-baseline.md
references/scatter-overlay-points.md
references/scifigurehub-benchmark.md
references/scifigurehub-manifest.json
references/unified-routing.md
references/vector-pdf-chart-extraction.md
references/weak-model-execution.md
scripts/audit_gallery_visuals.py
scripts/build_basic_gallery.py
scripts/build_china_mining_contour_gallery_case.py
scripts/build_china_mining_isogram_extraction.py
scripts/build_gallery_atlas.py
scripts/build_gallery_evidence.py
scripts/build_line_gallery_case.py
scripts/build_natcom_dose_response_case.py
scripts/build_natcom_fig5e_scatter_case.py
scripts/build_natcom_grouped_bar_case.py
scripts/build_natcom_polar_histogram_case.py
scripts/build_natcom_spatial_point_map_case.py
scripts/build_natcom_transmission_fig3_gallery_case.py
scripts/build_natmed_box_case.py
scripts/build_natmed_heatmap_case.py
scripts/build_nature_56055_scatter_case.py
scripts/build_nature_multifacet_boxplot_case.py
scripts/build_nature_pamies_case.py
scripts/build_nature_requested_cases.py
scripts/build_nature_six_cases.py
scripts/build_requested_nature_bar_gallery_cases.py
scripts/build_requested_nature_pie_gallery_case.py
scripts/build_requested_raster_gallery_cases.py
scripts/build_upset_gallery_cases.py
scripts/candidate_digitize_bar_chart.py
scripts/candidate_digitize_dose_response_pdf.py
scripts/candidate_digitize_heatmap.py
scripts/candidate_digitize_labelled_donut.py
scripts/candidate_digitize_lattice_composite.py
scripts/candidate_digitize_marker_line.py
scripts/candidate_digitize_outline_boxplot.py
scripts/candidate_digitize_scatter.py
scripts/candidate_digitize_split_fill_boxplot.py
scripts/digitize_boxplot.py
scripts/digitize_histogram.py
scripts/digitize_line_chart.py
scripts/evaluate_digitization.py
scripts/extraction_contract.py
scripts/extractor_registry.py
scripts/figure_spec.py
scripts/generate_synthetic_fixture.py
scripts/inspect_pdf_vectors.py
scripts/normalize_gallery_recreated_canvases.py
scripts/raster_digitizer_core.py
scripts/rebuild_time_series_cases.py
scripts/recreate_line_figure.py
scripts/run_bar_benchmark.py
scripts/run_boxplot_benchmark.py
scripts/run_histogram_benchmark.py
scripts/run_marker_line_benchmark.py
scripts/run_marker_line_spec.py
scripts/run_scatter_benchmark.py
scripts/run_synthetic_benchmark.py
scripts/source_coordinate_contract.py
scripts/test_bar_benchmark.py
scripts/test_boxplot_benchmark.py
scripts/test_candidate_digitize_bar_chart.py
scripts/test_candidate_digitize_heatmap.py
scripts/test_candidate_digitize_labelled_donut.py
scripts/test_candidate_digitize_lattice_composite.py
scripts/test_candidate_digitize_marker_line.py
scripts/test_candidate_digitize_outline_boxplot.py
scripts/test_candidate_digitize_scatter.py
scripts/test_candidate_digitize_split_fill_boxplot.py
scripts/test_candidate_dose_response.py
scripts/test_china_mining_isogram_extraction.py
scripts/test_digitize_boxplot.py
scripts/test_digitize_histogram.py
scripts/test_extraction_contract.py
scripts/test_figure_spec.py
scripts/test_gallery_china_mining_contour_case.py
scripts/test_gallery_natcom_polar_case.py
scripts/test_gallery_natcom_spatial_point_case.py
scripts/test_gallery_natcom_transmission_fig3_case.py
scripts/test_gallery_site.py
scripts/test_histogram_benchmark.py
scripts/test_raster_digitizer_core.py
scripts/test_recreate_line_figure.py
scripts/test_run_marker_line_benchmark.py
scripts/test_run_marker_line_spec.py
scripts/test_scatter_benchmark.py
scripts/test_skill_adaptive_execution.py
scripts/test_synthetic_benchmark.py
scripts/test_thu_digitizer_router.py
scripts/thu_digitizer.py
```

## 6. Files read for this evaluation

- `LICENSE`, `README.md`, `SKILL.md` (full, lines 1-343), `agents/openai.yaml`
- `references/`: `adaptive-execution.md`, `weak-model-execution.md`,
  `unified-routing.md`, `report-and-evolution.md`, `research-quality-baseline.md`,
  `official-source-data-validation.md`, `vector-pdf-chart-extraction.md`,
  `marker-line-candidate.md` (full)
- `gallery/ATTRIBUTION.md` (license context)
- `scripts/extractor_registry.py` (lines 35-124), `scripts/candidate_digitize_marker_line.py`
  (lines 150-189), plus targeted grep of all `.md`/`.py` for dash/solid/OCR/remote.

## 7. Things explicitly NOT done

- No `python` extraction command run (`thu_digitizer.py inspect`,
  `digitize_line_chart.py`, etc.) — see `evaluation.json` `NOT_RUN`.
- No production Skill install; no edits to any repo file; no PR.
- No upload of our F04-P01 image or data to any remote/OCR/vision service.
- No GUI automation.
