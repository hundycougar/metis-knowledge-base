// Bundle editor.src.js + TipTap into ../dist/editor.js (one IIFE, no runtime deps).
import { build } from "esbuild";

await build({
  entryPoints: ["editor.src.js"],
  outfile: "../dist/editor.js",
  bundle: true,
  format: "iife",
  minify: true,
  target: "es2019",
  legalComments: "eof",
  banner: { js: "/* Metis knowledge editor (TipTap). GENERATED: edit editor-src/editor.src.js, then `npm run build` there. */" },
});
