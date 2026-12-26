# WebAssembly spike

A throwaway experiment from Day 2. It answers one question early: **can C++ built with Emscripten be called from a Vite page on my machine?** If the answer is no, better to find out now than on Day 7.

The C++ here is a small FFT written out by hand (`src/fft.cpp`). The real engine will use KissFFT. What matters is the plumbing: how samples get into WebAssembly memory, how the result comes back, and which build flags make it work.

## What you need

| Tool | Version | Check with |
|---|---|---|
| Node.js | 22.12 or newer | `node --version` |
| Git | any | `git --version` |
| Emscripten SDK | the latest | `em++ --version` (after step 1) |

Install Node with `winget install OpenJS.NodeJS.LTS` if it is missing or older than 22.12, then open a new terminal.

## Steps (Windows)

Use **Command Prompt** (cmd) for the Emscripten steps. Its scripts behave the same everywhere, and PowerShell may refuse to run them.

**1. Install the Emscripten SDK once, outside this repository** (for example in `D:\Tools`):

```
cd /d D:\Tools
git clone https://github.com/emscripten-core/emsdk.git
cd emsdk
emsdk install latest
emsdk activate latest
```

This downloads a few hundred megabytes.

**2. In every new terminal, activate it before building:**

```
D:\Tools\emsdk\emsdk_env.bat
em++ --version
```

**3. Build and test the spike** (the same terminal, in this folder):

```
cd /d D:\Projects\Chordingo\spikes\wasm-fft
npm ci
npm run build:wasm
npm test
npm run dev
```

`npm run dev` prints an address such as `http://localhost:5173/`. Open it. The page should show something like this, with a tick next to the title:

```
Module loaded in 24.1 ms
FFT of 4096 samples at 22050 Hz took 2.4 ms
Loudest bin: 186 (1001.3 Hz). The tone was 1000 Hz and a bin is 5.38 Hz wide.
Magnitude there: 1858.572. Straight from the DFT definition: 1858.572.

PASS
```

Press Ctrl+C to stop the server. `npm run build` makes the production version in `dist/`. `npm run preview` serves it.

The generated files (`src/wasm/`) and `node_modules/` are not committed. The two commands that make them are `npm ci` and `npm run build:wasm`.

## What is here

| File | What it does |
|---|---|
| `src/fft.cpp` | The C++: one exported function, `fft_magnitudes(samples, n, magnitudes)`. |
| `scripts/build-wasm.mjs` | Runs `em++` with the flags below and writes `src/wasm/fft.d.ts`. |
| `src/fftWasm.ts` | Loads the module and wraps the function: copy samples in, call, copy the result out, free the memory. |
| `src/main.ts`, `index.html` | The page: a 1,000 Hz tone through the FFT, compared with a direct calculation. |
| `src/fftWasm.test.ts` | Vitest tests under Node: tone lands in the right bin, matches the textbook definition, 200 repeated calls, a 16 MiB input that forces memory to grow, bad lengths are rejected. |

## The build flags, and why

| Flag | Why |
|---|---|
| `-sMODULARIZE=1 -sEXPORT_ES6=1` | The module becomes a function that returns a Promise, exported as an ES module. Vite, Vitest and Web Workers can import that. |
| `-sENVIRONMENT=web,worker,node` | Runs on a page, in a Web Worker (where the engine will live) and under Node (the tests). |
| `-sALLOW_MEMORY_GROWTH=1` | A 4-minute song is about 21 MB of samples, more than the default memory. |
| `-sEXPORTED_FUNCTIONS=_fft_magnitudes,_malloc,_free` | `malloc` and `free` are not exported unless asked for, and JavaScript needs them to make room for the samples. |
| `-sEXPORTED_RUNTIME_METHODS=HEAPF32` | The view of memory that JavaScript copies samples into. Newer Emscripten versions no longer export it by default. |
| `-sINCOMING_MODULE_JS_API=locateFile,wasmBinary` | The only options JavaScript passes in. Newer Emscripten versions ignore any option that is not listed. |

## Things learned that the engine will need

- **Read `module.HEAPF32` again after any call that can allocate.** Memory can grow inside `malloc`, and a view taken earlier then points at a buffer that no longer exists. `src/fftWasm.ts` reads it only after both allocations.
- **Copy results out before `free`.** `slice()` copies, so the result stays valid.
- **The page passes `locateFile`** with the URL that Vite gives the `.wasm` file (`import ... from './wasm/fft.wasm?url'`). That works in `npm run dev` and in the production build.
- **Vite prints two warnings** during `npm run build`: `Module "path" has been externalized` and the same for `"fs"`. They come from the Node branches in the generated code, which the page never takes. They are harmless.
- **The test passes the `.wasm` bytes directly** (`wasmBinary`), so it does not depend on how the generated code finds its file.

## What was tested, and what was not

Tested by the assistant on Linux, with Emscripten 3.1.6, Node 22, Vite 8.4.6, Vitest 5.1.2 and TypeScript 7.1.2: the build, the 5 Vitest tests, the production build, and the page in headless Chrome 158 (both `npm run dev` and `npm run preview` end in PASS).

**Not tested:** Windows, and any Emscripten release newer than 3.1.6. The flags were checked against the release notes for the changes that matter here (`HEAPF32` and `_malloc` need to be exported, the factory returns a Promise, and `wasmBinary` is no longer an incoming option by default since 6.0.2), but that is reading, not running. If `npm run build:wasm` fails on your machine, copy the error message and send it over. Finding that out was the point of this spike.
