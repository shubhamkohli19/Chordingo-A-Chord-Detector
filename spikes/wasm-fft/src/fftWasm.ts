import createFftModule from './wasm/fft.js';

export interface Fft {
  /** Magnitude spectrum of `samples` (length a power of two, at least 2): samples.length / 2 + 1 values. */
  magnitudes(samples: Float32Array): Float32Array;
}

export interface LoadOptions {
  /** Where to fetch fft.wasm from. The page passes the URL that Vite gives the file. */
  locateFile?: (fileName: string) => string;
  /** The bytes of fft.wasm, when the caller has them already. The tests read the file and pass it in. */
  wasmBinary?: Uint8Array;
}

/** Load the WebAssembly module. With no options it looks for fft.wasm next to fft.js. */
export async function loadFft(options: LoadOptions = {}): Promise<Fft> {
  const module = await createFftModule(options);

  return {
    magnitudes(samples) {
      const n = samples.length;
      const outputLength = n / 2 + 1;
      const bytes = Float32Array.BYTES_PER_ELEMENT;

      const inputPointer = module._malloc(n * bytes);
      const outputPointer = module._malloc(outputLength * bytes);
      try {
        // Read module.HEAPF32 only now, after both mallocs: memory can grow in malloc,
        // and a view taken earlier would then point at the old, detached buffer.
        module.HEAPF32.set(samples, inputPointer / bytes);
        const status = module._fft_magnitudes(inputPointer, n, outputPointer);
        if (status !== 0) {
          throw new Error(`fft_magnitudes rejected its arguments (length ${n}: it must be a power of two, at least 2)`);
        }
        const start = outputPointer / bytes;
        return module.HEAPF32.slice(start, start + outputLength); // slice copies, so the result outlives free()
      } finally {
        module._free(inputPointer);
        module._free(outputPointer);
      }
    },
  };
}
