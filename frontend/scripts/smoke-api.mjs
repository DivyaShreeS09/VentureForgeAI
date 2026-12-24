import { readFileSync } from 'node:fs';
import { transformSync } from 'esbuild';

const base = process.argv[2];
if (!base?.startsWith('http://127.0.0.1:')) throw new Error('Use a loopback API URL');
const source = readFileSync(new URL('../src/services/api.ts', import.meta.url), 'utf8')
  .replace('import.meta.env.VITE_API_BASE_URL', JSON.stringify(`${base}/api/v1`))
  .replace('import.meta.env.VITE_HOSTED', 'undefined');
const { code } = transformSync(source, { loader: 'ts', format: 'esm' });
const api = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);
// Node's fetch has no cookie jar; replay the session cookie the way a browser would.
const realFetch = globalThis.fetch;
let cookie = '';
globalThis.fetch = async (url, init = {}) => {
  const headers = { ...(init.headers ?? {}), ...(cookie ? { Cookie: cookie } : {}) };
  const response = await realFetch(url, { ...init, headers });
  const set = response.headers.get('set-cookie');
  if (set) cookie = set.split(';')[0];
  return response;
};
const email = `smoke-${Date.now()}@example.com`;
const password = 'Smoke-Test-Pass-42';
await api.register({ email, password, display_name: 'Smoke', role: 'founder', age_group: 'adult' });
const startup = await api.createStartup({
  name: 'Frontend client smoke fixture',
  description: 'A neighborhood bakery selling fresh bread to local residents.',
  funding_answers: { problem_clarity: 2 },
});
const started = await api.analyzeStartup(startup.id);
const deadline = Date.now() + 90000;
let result;
while (Date.now() < deadline) {
  result = await api.getAnalysis(started.id);
  if (result.status !== 'RUNNING' && result.status !== 'PENDING') break;
  await new Promise(resolve => setTimeout(resolve, 200));
}
if (result?.status !== 'COMPLETED' || !result.business_plan || !result.judge_summary) {
  throw new Error(`Analysis failed: ${JSON.stringify(result)}`);
}
await api.deleteAccount(password);
console.log(JSON.stringify({ frontend_api_client: 'passed', analysis_id: result.id, status: result.status }));
