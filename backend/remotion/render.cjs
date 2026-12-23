const path = require('node:path');
const {createRequire} = require('node:module');

async function main() {
  const [root, browserExecutable] = process.argv.slice(2);
  const localRequire = createRequire(path.join(root, 'studio-runtime.cjs'));
  const {bundle} = localRequire('@remotion/bundler');
  const {renderMedia, selectComposition} = localRequire('@remotion/renderer');
  const serveUrl = await bundle({
    entryPoint: path.join(__dirname, 'scene.jsx'),
    outDir: path.join(__dirname, 'bundle'),
    rootDir: root,
    publicDir: path.join(__dirname, 'public'),
    webpackOverride: config => ({
      ...config, resolve: {...config.resolve, modules: [path.join(root, 'node_modules'), 'node_modules']},
    }),
  });
  const browser = {browserExecutable, onBrowserDownload: () => { throw new Error('Local Chrome is required'); }};
  const composition = await selectComposition({serveUrl, id: 'StudioScene', ...browser});
  await renderMedia({
    serveUrl, composition, ...browser, codec: 'h264', muted: true, concurrency: 1,
    outputLocation: path.join(__dirname, 'scene.mp4'),
  });
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
