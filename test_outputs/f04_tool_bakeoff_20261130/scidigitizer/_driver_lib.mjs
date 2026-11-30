// Evidence helper library for Issue #40 SciDigitizer bake-off.
// Written by the TESTER only inside the assigned evidence directory.
// No SciDigitizer source / algorithm is modified or reimplemented here.
import { deflateSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';

export const REPO = 'file:///C:/Users/Administrator/AppData/Local/Temp/opencode/bakeoff/scidigitizer/SciDigitizer';

export async function loadEngine() {
  const core = await import(`${REPO}/src/core.js`);
  const compute = await import(`${REPO}/src/compute-engine.js`);
  const traceOutput = await import(`${REPO}/src/trace-output.js`);
  const png = await import(`${REPO}/tools/png-decode.mjs`);
  return { core, compute, traceOutput, png };
}

export function sha256(buffer) {
  return createHash('sha256').update(buffer).digest('hex');
}

/* ---------- minimal dependency-free PNG encoder (evidence overlays only) ---------- */
const crcTable = (() => {
  const table = new Int32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    table[n] = c;
  }
  return table;
})();
function crc32(buf) {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < buf.length; i += 1) c = crcTable[(c ^ buf[i]) & 0xFF] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}
function chunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const tag = Buffer.from(type, 'ascii');
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([tag, data])));
  return Buffer.concat([len, tag, data, crc]);
}
export function encodePng(rgba, width, height) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; ihdr[9] = 6; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  const rows = Buffer.alloc(height * (1 + width * 4));
  for (let y = 0; y < height; y += 1) {
    const base = y * (1 + width * 4);
    rows[base] = 0;
    for (let x = 0; x < width; x += 1) {
      const s = (y * width + x) * 4;
      const d = base + 1 + x * 4;
      rows[d] = rgba[s]; rows[d + 1] = rgba[s + 1]; rows[d + 2] = rgba[s + 2]; rows[d + 3] = 255;
    }
  }
  return Buffer.concat([
    Buffer.from('89504e470d0a1a0a', 'hex'),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(rows, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

/* ---------- overlay drawing (marker legend is described in evidence README) ---------- */
export function putPixel(rgba, width, height, x, y, color, alpha = 1) {
  x = Math.round(x); y = Math.round(y);
  if (x < 0 || y < 0 || x >= width || y >= height) return;
  const i = (y * width + x) * 4;
  rgba[i] = Math.round(rgba[i] * (1 - alpha) + color[0] * alpha);
  rgba[i + 1] = Math.round(rgba[i + 1] * (1 - alpha) + color[1] * alpha);
  rgba[i + 2] = Math.round(rgba[i + 2] * (1 - alpha) + color[2] * alpha);
}
export function ring(rgba, width, height, cx, cy, radius, color, filled = false) {
  for (let dy = -Math.ceil(radius); dy <= Math.ceil(radius); dy += 1) {
    for (let dx = -Math.ceil(radius); dx <= Math.ceil(radius); dx += 1) {
      const d = Math.hypot(dx, dy);
      if (filled ? d <= radius : (d >= radius - 0.75 && d <= radius + 0.75)) {
        putPixel(rgba, width, height, cx + dx, cy + dy, color, 0.92);
      }
    }
  }
}
export function rectOutline(rgba, width, height, left, top, right, bottom, color) {
  for (let x = left; x <= right; x += 1) { putPixel(rgba, width, height, x, top, color); putPixel(rgba, width, height, x, bottom, color); }
  for (let y = top; y <= bottom; y += 1) { putPixel(rgba, width, height, left, y, color); putPixel(rgba, width, height, right, y, color); }
}
export function cross(rgba, width, height, cx, cy, size, color) {
  for (let d = -size; d <= size; d += 1) {
    putPixel(rgba, width, height, cx + d, cy, color);
    putPixel(rgba, width, height, cx, cy + d, color);
  }
}

/* ---------- provenance ----------
   Definitions are documented in README.md. No prior V5 data is used. */
export function classifyProvenance(point, options) {
  const { rgba, width, height, target, threshold, source = 'RAW' } = options;
  const { compositedColorDistance } = options.core;
  const px = Math.round(point.x), py = Math.round(point.y);
  let exact = null, nearest = Infinity, nearestAt = null;
  for (let dy = -2; dy <= 2; dy += 1) {
    for (let dx = -2; dx <= 2; dx += 1) {
      const x = px + dx, y = py + dy;
      if (x < 0 || y < 0 || x >= width || y >= height) continue;
      const i = (y * width + x) * 4;
      const d = compositedColorDistance(rgba[i], rgba[i + 1], rgba[i + 2], target);
      const geometric = Math.hypot(point.x - x, point.y - y);
      if (dx === 0 && dy === 0) exact = { x, y, d, rgb: [rgba[i], rgba[i + 1], rgba[i + 2]] };
      if (d <= threshold && geometric < nearest) { nearest = geometric; nearestAt = { x, y, d, rgb: [rgba[i], rgba[i + 1], rgba[i + 2]] }; }
    }
  }
  const inkAtExact = exact && exact.d <= threshold;
  let category;
  if (source === 'DISPLAYED_RESAMPLED') {
    category = 'RESAMPLED';
  } else if (inkAtExact) {
    category = 'DIRECT_SOURCE_PIXEL';
  } else if (nearestAt && nearest <= 1.5) {
    category = 'NEAREST_SOURCE_PIXEL_MATCH';
  } else if (point.anchor || point.userGuided) {
    category = 'MANUAL';
  } else if (point.automaticGuidance || point.occlusionGuide) {
    category = 'PREDICTED';
  } else if (point.observed === false || point.inferred || point.interpolated) {
    category = 'INTERPOLATED';
  } else {
    category = 'PREDICTED';
  }
  return {
    category,
    exact_pixel: exact ? `${exact.x},${exact.y}` : '',
    exact_rgb: exact ? exact.rgb.join(',') : '',
    exact_distance: exact ? Number(exact.d.toFixed(4)) : null,
    nearest_ink_pixel: nearestAt ? `${nearestAt.x},${nearestAt.y}` : '',
    nearest_ink_rgb: nearestAt ? nearestAt.rgb.join(',') : '',
    nearest_ink_distance_px: Number.isFinite(nearest) && nearestAt ? Number(nearest.toFixed(4)) : null,
    observed: point.observed === true,
    anchor: Boolean(point.anchor || point.userGuided),
    automaticGuidance: Boolean(point.automaticGuidance),
    occlusionGuide: Boolean(point.occlusionGuide),
  };
}

export function writeCsv(path, header, rows) {
  const esc = (v) => {
    if (v === null || v === undefined) return '';
    const s = String(v);
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  writeFileSync(path, [header.join(','), ...rows.map((r) => r.map(esc).join(','))].join('\r\n') + '\r\n', 'utf8');
}

export function writeJson(path, value) {
  writeFileSync(path, JSON.stringify(value, null, 2) + '\n', 'utf8');
}

export function serializablePath(path) {
  // Drop nothing: keep every provenance-relevant field, JSON-safe.
  return path.map((p) => JSON.parse(JSON.stringify(p)));
}
