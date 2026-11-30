#!/usr/bin/env node
/**
 * GUIDED run for Issue #40 SciDigitizer bake-off.
 * Uses ONLY the tool's own guided aids: manual seed clicks, guide points,
 * occlusion/legend mask, and Pen corridor. Every manual action is recorded.
 * Manual coordinates were chosen by inspecting the FIXED original image only
 * (see probe_image.log / inspect_zoom_*.png). No V5 results, TR01-TR12, 996
 * points, prior masks/overlays/CSV/JSON or expected coordinates were used.
 * AUTO and GUIDED results are never mixed.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import {
  loadEngine, sha256, classifyProvenance, writeCsv, writeJson,
  serializablePath, ring, cross, rectOutline, encodePng,
} from './_driver_lib.mjs';

const IMAGE = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/v2.1_real_paper_10.1002_adfm.75805_direct_root/curve_extraction_pilot_v1/panels/F04-P01/01_original.png';
const OUT = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/f04_tool_bakeoff_20261130/scidigitizer';
const rect = { left: 85, top: 51, right: 457, bottom: 327, width: 372, height: 276 };
const EXPECTED_SHA = '11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73';
const { core, compute, traceOutput, png } = await loadEngine();
const imageBytes = readFileSync(IMAGE);
if (sha256(imageBytes) !== EXPECTED_SHA) throw new Error('INPUT HASH MISMATCH');
const image = png.decodePng(IMAGE);
if (image.width !== 460 || image.height !== 365) throw new Error('INPUT SIZE MISMATCH');

const started = performance.now();
const manualActions = [];
const note = (label, value) => console.log(`[GUIDED] ${label}: ${JSON.stringify(value)}`);
const action = (kind, detail) => {
  const entry = { index: manualActions.length + 1, kind, detail };
  manualActions.push(entry);
  note(`manual_action_${entry.index}`, entry);
};

/* ---- MANUAL ACTION 1: legend/occlusion mask (tool's exclusion aid) ----
   Region observed in the original image: legend red text y=220..259 and grey
   text y=270..309 for x=220..445 (see probe_image.log). No curve ink there. */
const legendMask = { left: 210, top: 215, right: 448, bottom: 313 };
action('draw_legend_occlusion_mask', {
  rect: legendMask,
  aid: 'tool exclusions (occlusion / legend mask)',
  rationale: 'manual visual inspection of the fixed image; legend text and swatches observed at x=220..445,y=220..309; no curve ink in this region',
});

/* ---- MANUAL ACTIONS 2..5: seed picks and guide points per curve ----
   All coordinates come from reading the original image (probe_image.log runs).
   Red/grey identity hints are used ONLY for naming after extraction, never
   passed to the engine. */
const sets = [
  {
    id: 'g1_red_solid',
    identity_hint: 'Modified Cu (red solid)',
    seed: { x: 136, y: 140 },
    guides: [[150, 123], [175, 104], [190, 99], [220, 94], [260, 93], [350, 92], [400, 91]],
    rationale: 'isolated red ink at x=136 y=138-142; monotonic rising branch to y~91 plateau',
  },
  {
    id: 'g2_red_dashed',
    identity_hint: 'Modified Cu with Zn (red dashed)',
    seed: { x: 136, y: 98 },
    guides: [[150, 96], [175, 95], [205, 96], [240, 94], [300, 92], [400, 91]],
    rationale: 'isolated red dash at x=136 y=98-99, above the red solid branch; repeated dashes at 150,175,205',
  },
  {
    id: 'g3_grey_dashed',
    identity_hint: 'Normal Cu with Zn (grey dashed)',
    seed: { x: 136, y: 173 },
    guides: [[150, 141], [160, 124], [205, 101], [220, 98], [260, 93]],
    rationale: 'isolated grey dash at x=136 y=173-174; repeated grey dashes at 150-160; converges toward plateau by x=220',
  },
  {
    id: 'g4_grey_solid',
    identity_hint: 'Normal Cu (grey solid)',
    seed: { x: 136, y: 275 },
    guides: [[140, 256], [150, 212], [160, 175], [175, 135], [190, 112], [205, 101], [220, 98], [260, 93]],
    rationale: 'isolated dark grey ink at x=136 y=269-282; steep rise to plateau by x=220',
  },
];
for (const set of sets) action('pick_seed_and_guides', {
  set: set.id, seed: set.seed, guides: set.guides, rationale: set.rationale,
  aid: 'tool seed click + guide points',
});

const provenanceRows = [];
const series = [];
const savedForAvoidance = [];
const colorDistance = (a, b) => Math.hypot(a.r - b.r, a.g - b.g, a.b - b.b);
const colors = {
  DIRECT_SOURCE_PIXEL: [0, 220, 0],
  NEAREST_SOURCE_PIXEL_MATCH: [0, 210, 255],
  INTERPOLATED: [255, 140, 0],
  PREDICTED: [255, 0, 0],
  RESAMPLED: [255, 230, 0],
  MANUAL: [255, 0, 255],
};

function auditAndOverlay(set, rawPath, displayed, sample, threshold, overlay, attempts) {
  let directRaw = 0, directDisplayed = 0;
  for (const [scope, points, source, radius, filled] of [
    ['GUIDED_RAW', rawPath, 'RAW', 3, false],
    ['GUIDED_DISPLAYED', displayed, 'DISPLAYED_RESAMPLED', 1.6, true],
  ]) {
    let direct = 0;
    points.forEach((point, index) => {
      const audit = classifyProvenance(point, {
        core, rgba: image.rgba, width: image.width, height: image.height,
        target: sample, threshold, source,
      });
      if (audit.category === 'DIRECT_SOURCE_PIXEL') direct += 1;
      provenanceRows.push([
        'GUIDED', scope, set.id, index, point.x, point.y, audit.category,
        audit.exact_pixel, audit.exact_rgb, audit.exact_distance,
        audit.nearest_ink_pixel, audit.nearest_ink_rgb, audit.nearest_ink_distance_px,
        audit.observed, audit.anchor, audit.automaticGuidance, audit.occlusionGuide,
        sample.r, sample.g, sample.b, threshold,
      ]);
      ring(overlay, image.width, image.height, point.x, point.y, radius, colors[audit.category], filled);
    });
    if (scope === 'GUIDED_RAW') directRaw = direct; else directDisplayed = direct;
  }
  return {
    raw_direct_ratio: rawPath.length ? directRaw / rawPath.length : null,
    displayed_direct_ratio: displayed.length ? directDisplayed / displayed.length : null,
  };
}

function traceOne(set, overlay, { penMask = null, guidesOverride = null, label = null } = {}) {
  const auditSet = label ? { ...set, id: label } : set;
  const seed = { ...set.seed };
  const sample = core.sampleRepresentativeColor(image.rgba, image.width, image.height, seed);
  const preliminary = core.estimateColorThreshold(image.rgba, image.width, image.height, seed, sample);
  const snapped = core.snapTargetPoint({
    rgba: image.rgba, width: image.width, height: image.height,
    rect, point: seed, target: sample, threshold: preliminary,
    exclusions: [legendMask], inclusionMask: penMask,
  });
  const snappedSeed = { x: snapped.x, y: snapped.y };
  const threshold = core.estimateColorThreshold(
    image.rgba, image.width, image.height, snappedSeed, sample,
  );
  const classified = compute.runComputeOperation('classify-target', {
    rect, seed: snappedSeed, target: sample, threshold,
    exclusions: [legendMask], inclusionMask: penMask,
  }, image);
  const targetStyle = classified.markerInference?.detected
    ? 'markers' : (classified.lineInference?.style ?? 'line');
  const autoStyleConfidence = classified.markerInference?.detected
    ? classified.markerInference.confidence : (classified.lineInference?.confidence ?? 1);
  const matchingDistance = Math.max(16, threshold * 1.5);
  const avoidPaths = savedForAvoidance
    .filter((saved) => colorDistance(saved.color, sample) <= matchingDistance)
    .map((saved) => saved.path);
  const anchors = [
    { ...snappedSeed, anchorId: `${set.id}-seed`, userGuided: true },
    ...(guidesOverride ?? set.guides).map(([x, y], i) => ({ x, y, anchorId: `${set.id}-g${i + 1}`, userGuided: true })),
  ];
  const traced = compute.runComputeOperation('trace-line', {
    rect, anchors, target: sample, threshold,
    exclusions: [legendMask],
    strictGuideCorridor: false,
    avoidPaths, avoidanceRadius: 2.5,
    inclusionMask: penMask,
    maxJump: 14, maxGap: 24,
    targetStyle: targetStyle === 'markers' ? 'line' : targetStyle,
    autoPatternedStyle: Boolean(!classified.markerInference?.detected)
      && ['dashed', 'dashdot', 'dotted'].includes(targetStyle),
    autoStyleConfidence, refinementMode: 'full', orientationMode: 'auto',
  }, image);
  const rawPath = serializablePath(traced.path ?? []);
  const outputOptions = {
    parameters: { samplingMode: 'geometry' }, orientation: traced.orientation,
    guides: anchors, width: image.width, height: image.height, rect,
    inclusionMask: penMask,
  };
  const displayed = traceOutput.prepareTraceOutput(rawPath, {
    ...outputOptions, count: 100,
  }).path;
  const ratios = auditAndOverlay(auditSet, rawPath, displayed, sample, threshold, overlay, []);
  cross(overlay, image.width, image.height, snappedSeed.x, snappedSeed.y, 5, [255, 0, 255]);
  return {
    set: auditSet.id,
    seedRequested: seed, seedSnapped: snappedSeed,
    targetColor: sample, threshold,
    classification: {
      markerDetected: classified.markerInference?.detected ?? null,
      lineStyle: classified.lineInference?.style ?? null,
      lineConfidence: classified.lineInference?.confidence ?? null,
    },
    guides: anchors.map((a) => ({ x: a.x, y: a.y, anchorId: a.anchorId })),
    automatic_same_color_avoidance_count: avoidPaths.length,
    pen: penMask ? { used: true, width_px: 12, stroke: PEN_STROKE } : { used: false },
    orientation: traced.orientation, tracedStyle: traced.targetStyle, autoFallback: traced.autoFallback,
    rawPointCount: rawPath.length, displayedPointCount: displayed.length,
    xRange: rawPath.length ? [rawPath[0].x, rawPath.at(-1).x] : null,
    yRange: rawPath.length ? [Math.min(...rawPath.map((p) => p.y)), Math.max(...rawPath.map((p) => p.y))] : null,
    ...ratios,
    rawPath, displayedPath: serializablePath(displayed),
  };
}

/* Pen corridor stroke (manual, tool's Pen aid) for the red-dashed curve. */
const PEN_STROKE = [[133, 98], [140, 98], [150, 96], [160, 96], [175, 95], [190, 95], [205, 96], [220, 94], [260, 93], [300, 92], [400, 91], [445, 91]];
function penCorridor(strokes, diameter) {
  const data = new Uint8Array(image.width * image.height);
  const radius = diameter / 2;
  for (const points of strokes) for (let index = 1; index < points.length; index += 1) {
    const [x0, y0] = points[index - 1], [x1, y1] = points[index];
    const steps = Math.ceil(Math.hypot(x1 - x0, y1 - y0));
    for (let step = 0; step <= steps; step += 1) {
      const x = x0 + (x1 - x0) * step / steps, y = y0 + (y1 - y0) * step / steps;
      for (let yy = Math.max(0, Math.floor(y - radius)); yy <= Math.min(image.height - 1, y + radius); yy += 1) {
        for (let xx = Math.max(0, Math.floor(x - radius)); xx <= Math.min(image.width - 1, x + radius); xx += 1) {
          if (Math.hypot(xx - x, yy - y) <= radius) data[yy * image.width + xx] = 1;
        }
      }
    }
  }
  return core.prepareInclusionMask(data, image.width, image.height, 'local');
}

const overlay = new Uint8ClampedArray(image.rgba);
rectOutline(overlay, image.width, image.height, rect.left, rect.top, rect.right, rect.bottom, [0, 90, 255]);
rectOutline(overlay, image.width, image.height, legendMask.left, legendMask.top, legendMask.right, legendMask.bottom, [255, 0, 255]);

for (const set of sets) {
  const attempts = [];
  let result = null;
  try {
    result = traceOne(set, overlay);
    attempts.push({ attempt: 1, guides: result.guides.length, status: 'OK' });
    note(`${set.id}_OK`, {
      orientation: result.orientation, style: result.tracedStyle,
      raw: result.rawPointCount, displayed: result.displayedPointCount,
      directRatioRaw: result.raw_direct_ratio, xRange: result.xRange, yRange: result.yRange,
    });
  } catch (error) {
    attempts.push({ attempt: 1, guides: set.guides.length + 1, status: 'FAILED', error: String(error?.stack ?? error) });
    note(`${set.id}_attempt1_FAILED`, String(error?.message ?? error));
    // One documented fallback attempt: fewer guides (only seed + first 3), no algorithm change.
    try {
      result = traceOne(set, overlay, { guidesOverride: set.guides.slice(0, 3) });
      attempts.push({ attempt: 2, guides: 4, status: 'OK' });
      note(`${set.id}_attempt2_OK`, { raw: result.rawPointCount, displayed: result.displayedPointCount });
    } catch (error2) {
      attempts.push({ attempt: 2, guides: 4, status: 'FAILED', error: String(error2?.stack ?? error2) });
      note(`${set.id}_attempt2_FAILED`, String(error2?.message ?? error2));
    }
  }
  series.push({ ...set, attempts, result });
  if (result) {
    savedForAvoidance.push({ color: result.targetColor, path: result.rawPath });
    writeCsv(`${OUT}/guided_raw_${set.id}.csv`,
      ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'occlusionGuide', 'confidence'],
      result.rawPath.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided,
        p.automaticGuidance, p.occlusionGuide, p.confidence]));
    writeCsv(`${OUT}/guided_display_${set.id}.csv`,
      ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'occlusionGuide', 'confidence'],
      result.displayedPath.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided,
        p.automaticGuidance, p.occlusionGuide, p.confidence]));
  }
}

/* Pen-corridor sub-run on red dashed (tool aid, manual stroke). */
action('paint_pen_corridor', {
  target: 'g2_red_dashed', width_px: 12, stroke_points: PEN_STROKE,
  aid: 'tool Pen corridor (prepareInclusionMask local)',
});
let penRun = { status: 'NOT_RUN' };
try {
  const penSet = sets[1];
  const penMask = penCorridor([PEN_STROKE], 12);
  penRun = { status: 'OK', result: traceOne(penSet, overlay, { penMask, label: 'g2_red_dashed_pen' }) };
  note('pen_subrun_OK', {
    raw: penRun.result.rawPointCount, displayed: penRun.result.displayedPointCount,
    directRatioRaw: penRun.result.raw_direct_ratio,
  });
  writeCsv(`${OUT}/guided_pen_raw_red_dashed.csv`,
    ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'occlusionGuide', 'confidence'],
    penRun.result.rawPath.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided,
      p.automaticGuidance, p.occlusionGuide, p.confidence]));
} catch (error) {
  penRun = { status: 'FAILED', error: String(error?.stack ?? error) };
  note('pen_subrun_FAILED', penRun.error);
}

writeFileSync(`${OUT}/guided_overlay.png`, encodePng(overlay, image.width, image.height));

const result = {
  mode: 'GUIDED',
  verdict: series.filter((s) => s.result).length === 4 ? 'PARTIAL_OK' : 'PARTIAL_FAILED',
  input: { image: IMAGE, sha256: sha256(imageBytes), width: image.width, height: image.height, plotBoxHalfOpen: [85, 51, 457, 327] },
  tool: { source: 'https://github.com/quchongbing/SciDigitizer', headCommit: '5985c3dd85135e9e92ad508a3c7bc7c2a4e03f77', tag: 'v0.20.0-preview.3.24', license: 'MIT', runModeUsed: 'headless Node ESM compute engine (same as browser/desktop Worker)' },
  manual_actions: manualActions,
  legend_mask_used: legendMask,
  series,
  pen_subrun: penRun,
  four_series_identity: series.map((s) => ({
    set: s.id, hint: s.identity_hint,
    status: s.result ? `EXTRACTED (${s.result.rawPointCount} raw points)` : 'FAILED',
    inferred_style: s.result?.tracedStyle ?? null,
    orientation: s.result?.orientation ?? null,
  })),
  calibration: 'NOT_RUN (value-axis calibration needs manual tick picks; pixel coordinates exported for provenance)',
  durations: { totalMs: performance.now() - started },
};
writeJson(`${OUT}/guided_result.json`, result);
writeCsv(`${OUT}/PIXEL_PROVENANCE_GUIDED.csv`, [
  'mode', 'scope', 'series', 'point_index', 'x_px', 'y_px', 'category',
  'exact_pixel', 'exact_rgb', 'exact_color_distance',
  'nearest_ink_pixel', 'nearest_ink_rgb', 'nearest_ink_distance_px',
  'observed', 'anchor', 'automaticGuidance', 'occlusionGuide',
  'target_r', 'target_g', 'target_b', 'threshold',
], provenanceRows);
console.log(`[GUIDED] DONE ok=${series.filter((s) => s.result).length}/4 elapsedMs=${result.durations.totalMs.toFixed(1)}`);
