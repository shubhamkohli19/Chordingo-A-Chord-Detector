/** A test tone: `length` samples of a sine wave at `frequencyHz`. */
export function sineTone(length: number, frequencyHz: number, sampleRate: number, amplitude = 1): Float32Array {
  const samples = new Float32Array(length);
  for (let i = 0; i < length; i++) {
    samples[i] = amplitude * Math.sin((2 * Math.PI * frequencyHz * i) / sampleRate);
  }
  return samples;
}

/** Magnitude of one bin, from the definition of the discrete Fourier transform. Slow, and independent of the WebAssembly code. */
export function directDftMagnitude(samples: Float32Array, bin: number): number {
  let real = 0;
  let imaginary = 0;
  for (let i = 0; i < samples.length; i++) {
    const angle = (-2 * Math.PI * bin * i) / samples.length;
    real += (samples[i] ?? 0) * Math.cos(angle);
    imaginary += (samples[i] ?? 0) * Math.sin(angle);
  }
  return Math.hypot(real, imaginary);
}

/** Index of the largest value. */
export function peakIndex(values: ArrayLike<number>): number {
  let best = 0;
  for (let i = 1; i < values.length; i++) {
    if ((values[i] ?? -Infinity) > (values[best] ?? -Infinity)) {
      best = i;
    }
  }
  return best;
}
