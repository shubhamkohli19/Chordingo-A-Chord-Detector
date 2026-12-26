import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { loadFft, type Fft } from './fftWasm';
import { directDftMagnitude, peakIndex, sineTone } from './reference';

let fft: Fft;

beforeAll(async () => {
  // Hand the module the bytes directly: the test then does not depend on how the generated glue code finds its file.
  fft = await loadFft({ wasmBinary: readFileSync(new URL('./wasm/fft.wasm', import.meta.url)) });
});

describe('wasm FFT', () => {
  it('puts a pure tone in the expected bin', () => {
    const sampleRate = 22050;
    const length = 4096;
    const binWidth = sampleRate / length;
    for (const frequency of [440, 1000, 3000]) {
      const magnitudes = fft.magnitudes(sineTone(length, frequency, sampleRate));
      expect(magnitudes).toHaveLength(length / 2 + 1);
      expect(Math.abs(peakIndex(magnitudes) * binWidth - frequency)).toBeLessThanOrEqual(binWidth);
    }
  });

  it('agrees with the definition of the discrete Fourier transform', () => {
    const length = 256;
    const samples = new Float32Array(length);
    let seed = 12345;
    for (let i = 0; i < length; i++) {
      seed = (seed * 1664525 + 1013904223) >>> 0; // a small deterministic random generator
      samples[i] = seed / 2 ** 32 - 0.5;
    }
    const magnitudes = fft.magnitudes(samples);
    for (const bin of [0, 1, 7, 64, 100, 128]) {
      expect(magnitudes[bin]).toBeCloseTo(directDftMagnitude(samples, bin), 3);
    }
  });

  it('gives the right height for a full-scale tone exactly on a bin', () => {
    const length = 1024;
    const magnitudes = fft.magnitudes(sineTone(length, 64, length)); // 64 whole cycles
    expect(magnitudes[64]).toBeCloseTo(length / 2, 2);
    expect(magnitudes[10]).toBeLessThan(1e-2);
  });

  it('can be called many times and with a large input, so memory is released and can grow', () => {
    for (let i = 0; i < 200; i++) {
      fft.magnitudes(new Float32Array(1 << 14));
    }
    const big = fft.magnitudes(sineTone(1 << 22, 1000, 22050)); // 16 MiB in, 8 MiB out: more than the default memory
    expect(big).toHaveLength((1 << 21) + 1);
  });

  it('rejects lengths that are not a power of two', () => {
    expect(() => fft.magnitudes(new Float32Array(1000))).toThrow(/power of two/);
    expect(() => fft.magnitudes(new Float32Array(1))).toThrow(/power of two/);
  });
});
