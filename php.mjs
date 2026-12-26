import load from './loader.mjs';

// Each invocation owns the Emscripten filesystem and PHP request state.
export async function run(source, wasmBinary) {
  if (source.includes('\0')) throw new TypeError('NUL in PHP source');
  if (!wasmBinary) {
    const response = await fetch(new URL('./php.wasm', import.meta.url));
    if (!response.ok) throw new Error(response.statusText);
    wasmBinary = await response.arrayBuffer();
  }
  const runtime = await new Promise((resolve, reject) => {
    const config = {
      instantiateWasm(imports, ready) {
        WebAssembly.instantiate(wasmBinary, imports)
          .then(result => ready(result.instance ?? result))
          .catch(reject);
      },
      onAbort: reject,
      onRuntimeInitialized: () => resolve(config),
    };
    load('PHP', config, {});
  });
  if (runtime._php_wasm_init() !== 0) throw new Error('PHP startup failed');
  runtime.ccall('wasm_set_php_code', null, ['string'], ['?>' + source]);
  const status = runtime._wasm_sapi_handle_request();
  const read = name => runtime.FS.readFile('/tmp/' + name, { encoding: 'utf8' });
  return { status, stdout: read('stdout'), stderr: read('stderr') };
}
