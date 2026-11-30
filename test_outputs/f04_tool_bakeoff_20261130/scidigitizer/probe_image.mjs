// Tester-only image inspection aid: locate ink runs in the FIXED original image.
// Not part of SciDigitizer and not an algorithm change.
import { loadEngine } from './_driver_lib.mjs';
const { png } = await loadEngine();
const img = png.decodePng('E:/Zinc_batters_datas/Figure_digitization/test_outputs/v2.1_real_paper_10.1002_adfm.75805_direct_root/curve_extraction_pilot_v1/panels/F04-P01/01_original.png');
const pick = (x, y) => {
  const i = (y * img.width + x) * 4;
  return [img.rgba[i], img.rgba[i + 1], img.rgba[i + 2]];
};
const isRed = (r, g, b) => r - g > 30 && r - b > 25 && r > 140;
const isGreyInk = (r, g, b) => Math.abs(r - g) < 12 && Math.abs(g - b) < 12 && r < 215 && r > 70;
for (const x of [133, 136, 140, 150, 160, 175, 190, 205, 220, 240, 260, 280, 300, 350, 400, 440, 445]) {
  const red = [], grey = [];
  for (let y = 60; y <= 325; y += 1) {
    const [r, g, b] = pick(x, y);
    if (isRed(r, g, b)) red.push(y);
    if (isGreyInk(r, g, b)) grey.push(y);
  }
  const runs = (arr) => arr.length ? arr.reduce((acc, y) => {
    const last = acc.at(-1);
    if (last && y - last[1] <= 1) last[1] = y; else acc.push([y, y]);
    return acc;
  }, []).map(([a, b]) => `${a}-${b}`).join(' ') : '-';
  console.log(`x=${x} RED=[${runs(red)}] GREY=[${runs(grey)}]`);
}
