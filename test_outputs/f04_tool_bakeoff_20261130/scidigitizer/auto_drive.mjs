#!/usr/bin/env node
/**
 * AUTO run for Issue #40 SciDigitizer bake-off.
 * INPUT ALLOWED: original image + given plot box only.
 * NO manual seeds, NO guides, NO Pen, NO masks, NO legend-label hints passed to
 * the engine, NO prior V5 results / expected coordinates / masks / overlays.
 * The only seeds used are those returned by the tool's own `discover-colors`.
 */
import { readFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import {
  loadEngine, sha256, classifyProvenance, writeCsv, writeJson,
  serializablePath, ring, cross, rectOutline, encodePng,
} from './_driver_lib.mjs';

const IMAGE = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/v2.1_real_paper_10.1002_adfm.75805_direct_root/curve_extraction_pilot_v1/panels/F04-P01/01_original.png';
const OUT = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/f04_tool_bakeoff_20261130/scidigitizer';
// Fixed half-open plot box [x0,y0,x1,y1] = (85,51,457,327).
const rect = { left: 85, top: 51, right: 457, bottom: 327, width: 372, height: 276 };
const EXPECTED_SHA = '11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73';

const { core, compute, traceOutput, png } = await loadEngine();
const imageBytes = readFileSync(IMAGE);
const hash = sha256(imageBytes);
if (hash !== EXPECTED_SHA) {
  throw new Error(`INPUT HASH MISMATCH: ${hash} != ${EXPECTED_SHA}`);
}
const image = png.decodePng(IMAGE);
if (image.width !== 460 || image.height !== 365) {
  throw new Error(`INPUT SIZE MISMATCH: ${image.width}x${image.height}`);
}
const started = performance.now();
const log = [];
const note = (label, value) => {
  const record = { label, value };
  log.push(record);
  console.log(`[AUTO] ${label}: ${JSON.stringify(value)}`);
};

note('input_sha256', hash);
note('input_size', { bytes: imageBytes.length, width: image.width, height: image.height });
note('plot_box_half_open', [85, 51, 457, 327]);
note('engine', { mode: 'headless Node ESM via runComputeOperation (same deterministic engine as browser Worker / offline index.html)' });

/* ---- diagnostics: automatic plot detection and automatic legend scan (NOT applied) ---- */
let autoPlotRect = null, legendSuggestions = [], legendError = null;
try { autoPlotRect = core.detectPlotRect(image.rgba, image.width, image.height); }
catch (error) { legendError = String(error); }
try {
  legendSuggestions = core.suggestInterferenceMasks({
    rgba: image.rgba, width: image.width, height: image.height, plotRect: rect, exclusions: [],
  });
} catch (error) { legendError = String(error); }
note('auto_plot_rect_diagnostic_not_used', autoPlotRect);
note('auto_legend_suggestions_diagnostic_NOT_applied_in_AUTO', legendSuggestions);
if (legendError) note('legend_diagnostic_error', legendError);

/* ---- AUTO color/curve discovery ---- */
let candidates = [];
try {
  candidates = compute.runComputeOperation('discover-colors', {
    plotRect: rect, exclusions: [], maxResults: 8,
  }, image);
  note('discover_colors_result', candidates);
} catch (error) {
  note('discover_colors_FAILED', String(error?.stack ?? error));
}

/* ---- one-click auto trace of each discovered candidate (faithful replication of
   app.js color-suggestion chip -> selectTraceTarget(suggestion.seed) -> traceCurrentCurve) ---- */
const series = [];
const provenanceRows = [];
const overlay = new Uint8ClampedArray(image.rgba);
const colorDistance = (a, b) => Math.hypot(a.r - b.r, a.g - b.g, a.b - b.b);
const savedForAvoidance = [];

for (let index = 0; index < candidates.length; index += 1) {
  const candidate = candidates[index];
  const record = {
    index,
    status: 'NOT_RUN',
    candidate,
    manual_actions: [],
    seed_origin: 'TOOL_AUTO_DISCOVERED_SEED',
    error: null,
  };
  try {
    const seedPoint = { x: candidate.seed.x, y: candidate.seed.y };
    const sampled = core.sampleRepresentativeColor(image.rgba, image.width, image.height, seedPoint);
    record.sampled_color = sampled;
    const preliminaryThreshold = core.estimateColorThreshold(
      image.rgba, image.width, image.height, seedPoint, sampled,
    );
    const snapped = core.snapTargetPoint({
      rgba: image.rgba, width: image.width, height: image.height,
      rect, point: seedPoint, target: sampled, threshold: preliminaryThreshold,
      exclusions: [], inclusionMask: null,
    });
    const snappedPoint = { x: snapped.x, y: snapped.y };
    record.snapped_seed = snappedPoint;
    const threshold = core.estimateColorThreshold(
      image.rgba, image.width, image.height, snappedPoint, sampled,
    );
    record.threshold = threshold;
    const classified = compute.runComputeOperation('classify-target', {
      rect, seed: snappedPoint, target: sampled, threshold, exclusions: [], inclusionMask: null,
    }, image);
    record.classification = {
      markerDetected: classified.markerInference?.detected ?? null,
      lineStyle: classified.lineInference?.style ?? null,
      lineConfidence: classified.lineInference?.confidence ?? null,
    };
    const targetStyle = classified.markerInference?.detected
      ? 'markers' : (classified.lineInference?.style ?? 'line');
    const autoStyleConfidence = classified.markerInference?.detected
      ? classified.markerInference.confidence : (classified.lineInference?.confidence ?? 1);
    const matchingDistance = Math.max(16, threshold * 1.5);
    const avoidPaths = savedForAvoidance
      .filter((saved) => colorDistance(saved.color, sampled) <= matchingDistance)
      .map((saved) => saved.path);
    record.automatic_same_color_avoidance_count = avoidPaths.length;
    const targetStyleForTrace = targetStyle === 'markers' ? 'line' : targetStyle;
    const traced = compute.runComputeOperation('trace-line', {
      rect,
      anchors: [{
        x: snappedPoint.x, y: snappedPoint.y,
        anchorId: `auto-seed-${index + 1}`, userGuided: true,
      }],
      target: sampled,
      threshold,
      exclusions: [],
      strictGuideCorridor: false,
      avoidPaths,
      avoidanceRadius: 2.5,
      inclusionMask: null,
      maxJump: 14,
      maxGap: 24,
      targetStyle: targetStyleForTrace,
      autoPatternedStyle: Boolean(!classified.markerInference?.detected)
        && ['dashed', 'dashdot', 'dotted'].includes(targetStyle),
      autoStyleConfidence,
      refinementMode: 'full',
      orientationMode: 'auto',
    }, image);
    record.trace = {
      status: 'OK',
      orientation: traced.orientation,
      targetStyle: traced.targetStyle,
      autoFallback: traced.autoFallback,
      rawPointCount: traced.path?.length ?? 0,
      diagnostics: traced.parametricDiagnostics ? {
        topologyConfidence: traced.parametricDiagnostics.topologyConfidence,
        simpleCycle: traced.parametricDiagnostics.simpleCycle,
        simplePath: traced.parametricDiagnostics.simplePath,
      } : null,
      pathKeys: traced.path?.length ? Object.keys(traced.path[0]) : [],
    };
    const rawPath = serializablePath(traced.path ?? []);
    const outputOptions = {
      parameters: { samplingMode: 'geometry' },
      orientation: traced.orientation,
      guides: [{ x: snappedPoint.x, y: snappedPoint.y, anchorId: `auto-seed-${index + 1}`, userGuided: true }],
      width: image.width, height: image.height, rect,
    };
    const displayed = traceOutput.prepareTraceOutput(rawPath, {
      ...outputOptions, count: 100,
    }).path;
    record.trace.displayedPointCount = displayed.length;
    record.trace.rawPath = rawPath;
    record.trace.displayedPath = serializablePath(displayed);
    record.status = 'OK';
    savedForAvoidance.push({ color: sampled, path: rawPath });

    /* raw CSV export */
    writeCsv(`${OUT}/auto_raw_${index + 1}.csv`,
      ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'occlusionGuide', 'confidence'],
      rawPath.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided,
        p.automaticGuidance, p.occlusionGuide, p.confidence]));
    writeCsv(`${OUT}/auto_display_${index + 1}.csv`,
      ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'occlusionGuide', 'confidence'],
      displayed.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided,
        p.automaticGuidance, p.occlusionGuide, p.confidence]));

    /* provenance audit rows: raw and displayed */
    for (const [scope, points, source] of [
      ['AUTO_RAW', rawPath, 'RAW'],
      ['AUTO_DISPLAYED', displayed, 'DISPLAYED_RESAMPLED'],
    ]) {
      let direct = 0;
      points.forEach((point, pointIndex) => {
        const audit = classifyProvenance(point, {
          core, rgba: image.rgba, width: image.width, height: image.height,
          target: sampled, threshold, source,
        });
        if (audit.category === 'DIRECT_SOURCE_PIXEL') direct += 1;
        provenanceRows.push([
          'AUTO', scope, `candidate_${index + 1}`, pointIndex,
          point.x, point.y, audit.category,
          audit.exact_pixel, audit.exact_rgb, audit.exact_distance,
          audit.nearest_ink_pixel, audit.nearest_ink_rgb, audit.nearest_ink_distance_px,
          audit.observed, audit.anchor, audit.automaticGuidance, audit.occlusionGuide,
          sampled.r, sampled.g, sampled.b, threshold,
        ]);
      });
      record.trace[`${scope.toLowerCase()}_direct_ratio`] = points.length ? direct / points.length : null;
    }

    /* overlay: green direct, cyan nearest-match, orange predicted/interpolated,
       yellow resampled, magenta cross = auto seed */
    const colors = {
      DIRECT_SOURCE_PIXEL: [0, 220, 0],
      NEAREST_SOURCE_PIXEL_MATCH: [0, 210, 255],
      INTERPOLATED: [255, 140, 0],
      PREDICTED: [255, 0, 0],
      RESAMPLED: [255, 230, 0],
      MANUAL: [255, 0, 255],
    };
    for (const [points, source, radius] of [[rawPath, 'RAW', 3], [displayed, 'DISPLAYED_RESAMPLED', 1.6]]) {
      points.forEach((point) => {
        const audit = classifyProvenance(point, {
          core, rgba: image.rgba, width: image.width, height: image.height,
          target: sampled, threshold, source,
        });
        ring(overlay, image.width, image.height, point.x, point.y,
          radius, colors[audit.category], source === 'DISPLAYED_RESAMPLED');
      });
    }
    cross(overlay, image.width, image.height, snappedPoint.x, snappedPoint.y, 5, [255, 0, 255]);
    note(`auto_trace_${index + 1}_summary`, {
      candidateColor: candidate.color, seed: snappedPoint, style: targetStyleForTrace,
      orientation: traced.orientation, rawPoints: rawPath.length,
      displayedPoints: displayed.length,
      xRange: rawPath.length ? [rawPath[0].x, rawPath.at(-1).x] : null,
      yRange: rawPath.length ? [Math.min(...rawPath.map((p) => p.y)), Math.max(...rawPath.map((p) => p.y))] : null,
      directRatioRaw: record.trace.auto_raw_direct_ratio,
      directRatioDisplayed: record.trace.auto_displayed_direct_ratio,
    });
  } catch (error) {
    record.status = 'FAILED';
    record.error = String(error?.stack ?? error);
    note(`auto_trace_${index + 1}_FAILED`, record.error);
  }
  series.push(record);
}

rectOutline(overlay, image.width, image.height, rect.left, rect.top, rect.right, rect.bottom, [0, 90, 255]);
const { writeFileSync } = await import('node:fs');
writeFileSync(`${OUT}/auto_overlay.png`, encodePng(overlay, image.width, image.height));

/* ---- four-series identity result (identification hints from the fixed task only;
   never fed into the engine) ---- */
const identity = [
  { series: 'Modified Cu', hint: 'red solid', auto_status: 'NOT_DISCOVERED_AS_SEPARATE_SERIES' },
  { series: 'Modified Cu with Zn', hint: 'red dashed', auto_status: 'NOT_DISCOVERED_AS_SEPARATE_SERIES' },
  { series: 'Normal Cu', hint: 'grey solid', auto_status: 'NOT_DISCOVERED (discover-colors only finds chromatic curves)' },
  { series: 'Normal Cu with Zn', hint: 'grey dashed', auto_status: 'NOT_DISCOVERED (discover-colors only finds chromatic curves)' },
];
for (const record of series) {
  if (record.status !== 'OK') continue;
  const style = record.trace.targetStyle;
  const color = record.candidate.color;
  const redDominant = color.r > color.g + 20 && color.r > color.b + 20;
  if (redDominant && style !== 'dashed') identity[0].auto_status = `DISCOVERED as candidate_${record.index + 1} (style=${style})`;
  if (redDominant && style === 'dashed') identity[1].auto_status = `DISCOVERED as candidate_${record.index + 1} (style=${style})`;
}

const result = {
  mode: 'AUTO',
  verdict: series.some((s) => s.status === 'OK') ? 'PARTIAL' : 'BLOCKED',
  input: { image: IMAGE, sha256: hash, width: image.width, height: image.height, plotBoxHalfOpen: [85, 51, 457, 327] },
  tool: { source: 'https://github.com/quchongbing/SciDigitizer', headCommit: '5985c3dd85135e9e92ad508a3c7bc7c2a4e03f77', tag: 'v0.20.0-preview.3.24', license: 'MIT', runModeUsed: 'headless Node ESM compute engine (identical to browser/desktop Worker path)' },
  manual_actions: [],
  auto_diagnostics: { plotRectDetected: autoPlotRect, legendSuggestionsNotApplied: legendSuggestions },
  discovered_candidates: candidates,
  series,
  four_series_identity: identity,
  durations: { totalMs: performance.now() - started },
  operation_log: log,
};
writeJson(`${OUT}/auto_result.json`, result);
writeCsv(`${OUT}/PIXEL_PROVENANCE_AUTO.csv`, [
  'mode', 'scope', 'series', 'point_index', 'x_px', 'y_px', 'category',
  'exact_pixel', 'exact_rgb', 'exact_color_distance',
  'nearest_ink_pixel', 'nearest_ink_rgb', 'nearest_ink_distance_px',
  'observed', 'anchor', 'automaticGuidance', 'occlusionGuide',
  'target_r', 'target_g', 'target_b', 'threshold',
], provenanceRows);
console.log(`[AUTO] DONE series=${series.length} ok=${series.filter((s) => s.status === 'OK').length} elapsedMs=${result.durations.totalMs.toFixed(1)}`);
