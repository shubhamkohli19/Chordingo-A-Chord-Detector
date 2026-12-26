// Builds src/fft.cpp to src/wasm/fft.js and src/wasm/fft.wasm with Emscripten,
// and writes src/wasm/fft.d.ts so TypeScript knows what the module offers.
//
//     npm run build:wasm
//
// Needs em++ on the PATH: activate the Emscripten SDK in this terminal first (see README.md).

import { spawnSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';

const outDir = 'src/wasm';
const useShell = process.platform === 'win32'; // em++ is a .bat file on Windows

const probe = spawnSync('em++', ['--version'], { encoding: 'utf8', shell: useShell });
if (probe.error || probe.status !== 0) {
  console.error(
    [
      'Cannot run em++. Activate the Emscripten SDK in this terminal first:',
      '  Windows (PowerShell):  & "<emsdk folder>\\emsdk_env.ps1"',
      '  Linux, macOS, WSL:     source <emsdk folder>/emsdk_env.sh',
      'then check that  em++ --version  works, and run  npm run build:wasm  again.',
      'Setup steps are in README.md.',
    ].join('\n'),
  );
  process.exit(1);
}
console.log(probe.stdout.split('\n')[0]);

mkdirSync(outDir, { recursive: true });

const args = [
  'src/fft.cpp',
  '-std=c++17',
  '-O2',
  '-o', `${outDir}/fft.js`,
  '-sMODULARIZE=1', //                         wrap the module in a function that returns a Promise
  '-sEXPORT_ES6=1', //                         ...exported as an ES module, which Vite and Vitest import
  '-sENVIRONMENT=web,worker,node', //          runs on the page, in a Web Worker and under Node (for the tests)
  '-sALLOW_MEMORY_GROWTH=1', //                a long song needs more memory than the default
  '-sEXPORTED_FUNCTIONS=_fft_magnitudes,_malloc,_free',
  '-sEXPORTED_RUNTIME_METHODS=HEAPF32', //     lets JavaScript copy samples in and read results out
  '-sINCOMING_MODULE_JS_API=locateFile,wasmBinary', // the only options JavaScript passes in (src/fftWasm.ts); newer Emscripten ignores any others
];
console.log(['em++', ...args].join(' '));

const build = spawnSync('em++', args, { stdio: 'inherit', shell: useShell });
if (build.error || build.status !== 0) {
  console.error('\nem++ failed. The messages above say why. If they mention a flag, your Emscripten version may differ from the one in README.md.');
  process.exit(build.status ?? 1);
}

writeFileSync(
  `${outDir}/fft.d.ts`,
  `// Written by scripts/build-wasm.mjs. Do not edit.
export interface FftModule {
  _fft_magnitudes(samplesPtr: number, n: number, magnitudesPtr: number): number;
  _malloc(bytes: number): number;
  _free(pointer: number): void;
  /** A view of WebAssembly memory. Read it again after any call that can grow memory. */
  HEAPF32: Float32Array;
}
export interface FftModuleOptions {
  locateFile?: (fileName: string, scriptDirectory: string) => string;
  wasmBinary?: Uint8Array;
}
declare const createFftModule: (options?: FftModuleOptions) => Promise<FftModule>;
export default createFftModule;
`,
);
console.log(`\nWrote ${outDir}/fft.js, ${outDir}/fft.wasm and ${outDir}/fft.d.ts`);
