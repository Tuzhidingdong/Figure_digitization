#!/usr/bin/env node
/* GUIDED follow-up: Pen corridor isolation for the two contaminated grey curves.
   All Pen strokes are manual actions chosen from the original image only. */
import { readFileSync, writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import {
  loadEngine, sha256, classifyProvenance, writeCsv, writeJson,
  serializablePath, ring, cross, rectOutline, encodePng,
} from './_driver_lib.mjs';

const IMAGE = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/v2.1_real_paper_10.1002_adfm.75805_direct_root/curve_extraction_pilot_v1/panels/F04-P01/01_original.png';
const OUT = 'E:/Zinc_batters_datas/Figure_digitization/test_outputs/f04_tool_bakeoff_20261130/scidigitizer';
const rect = { left: 85, top: 51, right: 457, bottom: 327, width: 372, height: 276 };
const legendMask = { left: 210, top: 215, right: 448, bottom: 313 };
const { core, compute, traceOutput, png } = await loadEngine();
const bytes = readFileSync(IMAGE);
if (sha256(bytes) !== '11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73') throw new Error('HASH MISMATCH');
const image = png.decodePng(IMAGE);
const started = performance.now();
const manualActions = [];
const action = (kind, detail) => {
  const entry = { index: manualActions.length + 1, kind, detail };
  manualActions.push(entry);
  console.log(`[GUIDED_PEN] manual_action_${entry.index}: ${JSON.stringify(entry)}`);
};

const cases = [
  {
    id: 'pen_grey_dashed', hint: 'Normal Cu with Zn (grey dashed)',
    seed: { x: 136, y: 173 },
    guides: [[150, 141], [160, 124], [205, 101], [220, 98], [260, 93]],
    stroke: [[136, 173], [150, 141], [160, 124], [190, 105], [205, 101], [220, 98], [260, 93], [350, 92], [445, 91]],
    width: 12,
  },
  {
    id: 'pen_grey_solid', hint: 'Normal Cu (grey solid)',
    seed: { x: 136, y: 275 },
    guides: [[140, 256], [150, 212], [160, 175], [175, 135], [190, 112], [205, 101], [220, 98], [260, 93]],
    stroke: [[136, 275], [150, 212], [160, 175], [175, 135], [190, 112], [205, 101], [220, 98], [260, 93], [350, 92], [445, 91]],
    width: 14,
  },
];
for (const c of cases) {
  action('paint_pen_corridor_and_keep_seed_guides', {
    target: c.id, seed: c.seed, guides: c.guides,
    stroke_points: c.stroke, width_px: c.width,
    aid: 'tool Pen corridor + manual seed/guides',
    rationale: 'manual isolation of target route; excludes plot top frame and other same-colour branch',
  });
}

function maskFor(stroke, diameter) {
  const data = new Uint8Array(image.width * image.height);
  const r = diameter / 2;
  for (let i = 1; i < stroke.length; i += 1) {
    const [x0, y0] = stroke[i - 1], [x1, y1] = stroke[i];
    const steps = Math.ceil(Math.hypot(x1 - x0, y1 - y0));
    for (let s = 0; s <= steps; s += 1) {
      const x = x0 + (x1 - x0) * s / steps, y = y0 + (y1 - y0) * s / steps;
      for (let yy = Math.max(0, Math.floor(y - r)); yy <= Math.min(image.height - 1, y + r); yy += 1) {
        for (let xx = Math.max(0, Math.floor(x - r)); xx <= Math.min(image.width - 1, x + r); xx += 1) {
          if (Math.hypot(xx - x, yy - y) <= r) data[yy * image.width + xx] = 1;
        }
      }
    }
  }
  return core.prepareInclusionMask(data, image.width, image.height, 'local');
}

const provenanceRows = [];
const runs = [];
const overlay = new Uint8ClampedArray(image.rgba);
rectOutline(overlay, image.width, image.height, rect.left, rect.top, rect.right, rect.bottom, [0, 90, 255]);
rectOutline(overlay, image.width, image.height, legendMask.left, legendMask.top, legendMask.right, legendMask.bottom, [255, 0, 255]);
for (const c of cases) {
  const record = { id: c.id, hint: c.hint, status: 'NOT_RUN', error: null };
  try {
    const penMask = maskFor(c.stroke, c.width);
    const sample = core.sampleRepresentativeColor(image.rgba, image.width, image.height, c.seed);
    const prelim = core.estimateColorThreshold(image.rgba, image.width, image.height, c.seed, sample);
    const snapped = core.snapTargetPoint({
      rgba: image.rgba, width: image.width, height: image.height, rect,
      point: c.seed, target: sample, threshold: prelim,
      exclusions: [legendMask], inclusionMask: penMask,
    });
    const snappedSeed = { x: snapped.x, y: snapped.y };
    const threshold = core.estimateColorThreshold(image.rgba, image.width, image.height, snappedSeed, sample);
    const classified = compute.runComputeOperation('classify-target', {
      rect, seed: snappedSeed, target: sample, threshold,
      exclusions: [legendMask], inclusionMask: penMask,
    }, image);
    const style = classified.markerInference?.detected ? 'markers' : (classified.lineInference?.style ?? 'line');
    const confidence = classified.markerInference?.detected
      ? classified.markerInference.confidence : (classified.lineInference?.confidence ?? 1);
    const anchors = [
      { ...snappedSeed, anchorId: `${c.id}-seed`, userGuided: true },
      ...c.guides.map(([x, y], i) => ({ x, y, anchorId: `${c.id}-g${i + 1}`, userGuided: true })),
    ];
    const traced = compute.runComputeOperation('trace-line', {
      rect, anchors, target: sample, threshold, exclusions: [legendMask],
      strictGuideCorridor: false, avoidPaths: [], avoidanceRadius: 2.5,
      inclusionMask: penMask, maxJump: 14, maxGap: 24,
      targetStyle: style === 'markers' ? 'line' : style,
      autoPatternedStyle: ['dashed', 'dashdot', 'dotted'].includes(style),
      autoStyleConfidence: confidence, refinementMode: 'full', orientationMode: 'auto',
    }, image);
    const rawPath = serializablePath(traced.path ?? []);
    const displayed = traceOutput.prepareTraceOutput(rawPath, {
      parameters: { samplingMode: 'geometry' }, orientation: traced.orientation,
      guides: anchors, width: image.width, height: image.height, rect, inclusionMask: penMask,
      count: 100,
    }).path;
    let direct = 0;
    for (const [scope, points, source, radius] of [
      ['GUIDED_PEN_RAW', rawPath, 'RAW', 3],
      ['GUIDED_PEN_DISPLAYED', displayed, 'DISPLAYED_RESAMPLED', 1.6],
    ]) {
      points.forEach((point, index) => {
        const audit = classifyProvenance(point, {
          core, rgba: image.rgba, width: image.width, height: image.height,
          target: sample, threshold, source,
        });
        if (audit.category === 'DIRECT_SOURCE_PIXEL') direct += 1;
        provenanceRows.push([
          'GUIDED_PEN', scope, c.id, index, point.x, point.y, audit.category,
          audit.exact_pixel, audit.exact_rgb, audit.exact_distance,
          audit.nearest_ink_pixel, audit.nearest_ink_rgb, audit.nearest_ink_distance_px,
          audit.observed, audit.anchor, audit.automaticGuidance, audit.occlusionGuide,
          sample.r, sample.g, sample.b, threshold,
        ]);
        const color = {
          DIRECT_SOURCE_PIXEL: [0, 220, 0], NEAREST_SOURCE_PIXEL_MATCH: [0, 210, 255],
          INTERPOLATED: [255, 140, 0], PREDICTED: [255, 0, 0],
          RESAMPLED: [255, 230, 0], MANUAL: [255, 0, 255],
        }[audit.category];
        ring(overlay, image.width, image.height, point.x, point.y, radius, color, source !== 'RAW');
      });
    }
    cross(overlay, image.width, image.height, snappedSeed.x, snappedSeed.y, 5, [255, 0, 255]);
    Object.assign(record, {
      status: 'OK', seedRequested: c.seed, seedSnapped: snappedSeed,
      targetColor: sample, threshold,
      classification: { lineStyle: style, confidence },
      pen: { width_px: c.width, stroke: c.stroke },
      orientation: traced.orientation, tracedStyle: traced.targetStyle,
      rawPointCount: rawPath.length, displayedPointCount: displayed.length,
      xRange: rawPath.length ? [rawPath[0].x, rawPath.at(-1).x] : null,
      yRange: rawPath.length ? [Math.min(...rawPath.map((p) => p.y)), Math.max(...rawPath.map((p) => p.y))] : null,
      observedCount: rawPath.filter((p) => p.observed).length,
      frameContaminationCount: rawPath.filter((p) => p.y < 60 || p.x < 90 || p.x > 450).length,
      raw_direct_ratio: rawPath.length ? direct / rawPath.length : null,
      rawPath, displayedPath: serializablePath(displayed),
    });
    console.log(`[GUIDED_PEN] ${c.id}_OK: raw=${rawPath.length} displayed=${displayed.length} orientation=${traced.orientation} observed=${record.observedCount} frame=${record.frameContaminationCount}`);
    writeCsv(`${OUT}/guided_pen_raw_${c.id}.csv`,
      ['x_px', 'y_px', 'observed', 'anchor', 'automaticGuidance', 'confidence'],
      rawPath.map((p) => [p.x, p.y, p.observed, p.anchor || p.userGuided, p.automaticGuidance, p.confidence]));
  } catch (error) {
    record.status = 'FAILED';
    record.error = String(error?.stack ?? error);
    console.log(`[GUIDED_PEN] ${c.id}_FAILED: ${error?.message ?? error}`);
  }
  runs.push(record);
}
writeFileSync(`${OUT}/guided_pen_extra_overlay.png`, encodePng(overlay, image.width, image.height));
writeJson(`${OUT}/guided_pen_extra_result.json`, {
  mode: 'GUIDED_PEN_FOLLOWUP',
  manual_actions: manualActions,
  runs,
  durations: { totalMs: performance.now() - started },
});
writeCsv(`${OUT}/PIXEL_PROVENANCE_GUIDED_PEN.csv`, [
  'mode', 'scope', 'series', 'point_index', 'x_px', 'y_px', 'category',
  'exact_pixel', 'exact_rgb', 'exact_color_distance',
  'nearest_ink_pixel', 'nearest_ink_rgb', 'nearest_ink_distance_px',
  'observed', 'anchor', 'automaticGuidance', 'occlusionGuide',
  'target_r', 'target_g', 'target_b', 'threshold',
], provenanceRows);
console.log(`[GUIDED_PEN] DONE ok=${runs.filter((r) => r.status === 'OK').length}/2`);
