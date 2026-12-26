import { loadFft } from './fftWasm';
import { directDftMagnitude, peakIndex, sineTone } from './reference';
import wasmUrl from './wasm/fft.wasm?url';

const SAMPLE_RATE = 22050;
const LENGTH = 4096;
const TONE_HZ = 1000;

async function run(): Promise<string[]> {
  const lines: string[] = [];

  const started = performance.now();
  const fft = await loadFft({ locateFile: () => wasmUrl });
  lines.push(`Module loaded in ${(performance.now() - started).toFixed(1)} ms`);

  const samples = sineTone(LENGTH, TONE_HZ, SAMPLE_RATE);
  const before = performance.now();
  const magnitudes = fft.magnitudes(samples);
  lines.push(`FFT of ${LENGTH} samples at ${SAMPLE_RATE} Hz took ${(performance.now() - before).toFixed(2)} ms`);

  const binWidth = SAMPLE_RATE / LENGTH;
  const peak = peakIndex(magnitudes);
  const peakHz = peak * binWidth;
  lines.push(`Loudest bin: ${peak} (${peakHz.toFixed(1)} Hz). The tone was ${TONE_HZ} Hz and a bin is ${binWidth.toFixed(2)} Hz wide.`);

  const expected = directDftMagnitude(samples, peak);
  const actual = magnitudes[peak] ?? NaN;
  lines.push(`Magnitude there: ${actual.toFixed(3)}. Straight from the DFT definition: ${expected.toFixed(3)}.`);

  const peakIsRight = Math.abs(peakHz - TONE_HZ) <= binWidth;
  const magnitudeIsRight = Math.abs(actual - expected) < 1e-2 * expected;
  lines.push('');
  lines.push(peakIsRight && magnitudeIsRight ? 'PASS' : 'FAIL');
  return lines;
}

const output = document.getElementById('out');
run().then(
  (lines) => {
    if (output) output.textContent = lines.join('\n');
    document.body.dataset.status = lines.includes('PASS') ? 'pass' : 'fail';
  },
  (error: unknown) => {
    if (output) output.textContent = `FAIL\n\n${error instanceof Error ? (error.stack ?? error.message) : String(error)}`;
    document.body.dataset.status = 'fail';
  },
);
