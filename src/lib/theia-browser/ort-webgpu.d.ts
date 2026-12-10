// onnxruntime-web's package.json doesn't point TypeScript at its types, so
// load them (they declare "onnxruntime-web/webgpu" among others) directly.
// eslint-disable-next-line @typescript-eslint/triple-slash-reference -- a path import can't load an ambient declaration file
/// <reference path="../../../node_modules/onnxruntime-web/types.d.ts" />
