// Render each ratio three ways: the finished card, the logo alone, everything else alone.
// The last two are exact mattes for logo_check.py. Headless; no window opens.
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {openBrowser, renderStill, selectComposition} from '@remotion/renderer';

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(here, '../out');
// Set CHROME_PATH to use an installed Chrome; otherwise Remotion fetches its headless shell.
const browserExecutable = process.env.CHROME_PATH || null;
const chromeMode = browserExecutable ? 'chrome-for-testing' : 'headless-shell';

const serveUrl = await bundle({entryPoint: path.join(here, 'src/index.ts'), publicDir: path.join(out, 'public')});
const browser = await openBrowser('chrome', {browserExecutable, chromeMode});
try {
  for (const ratio of ['16x9', '1x1', '4x5', '9x16']) {
    for (const [layer, file] of [['all', `stills/${ratio}.png`], ['logo', `mattes/${ratio}_logo.png`],
      ['others', `mattes/${ratio}_others.png`]]) {
      const inputProps = {layer};
      const shared = {serveUrl, inputProps, puppeteerInstance: browser, browserExecutable, chromeMode};
      const composition = await selectComposition({...shared, id: `end-${ratio}`});
      await renderStill({...shared, composition, frame: 59, output: path.join(out, file), imageFormat: 'png'});
      console.log('rendered', file);
    }
  }
} finally {
  await browser.close({silent: true});
}
