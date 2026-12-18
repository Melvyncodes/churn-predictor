import {parseModel, score} from './risk.mjs?v=3';
const el = id => document.getElementById(id);
let model;
let selected = 0;
el('artifact').addEventListener('change', async () => {
  const version = ++selected;
  const file = el('artifact').files[0];
  model = undefined;
  el('panel').disabled = true;
  el('result').textContent = '';
  el('report').textContent = '';
  el('terms').replaceChildren();
  if (!file) { el('status').textContent = 'No trained artifact loaded.'; return; }
  try {
    if (file.size > 65_536) throw new TypeError('Choose an artifact below 64 KiB.');
    const response = await fetch(new URL('./audited-releases.json?v=3', import.meta.url));
    if (!response.ok) throw new TypeError('The reviewed release list is unavailable.');
    const parsed = parseModel(JSON.parse(await file.text()), await response.json());
    if (version !== selected) return;
    model = parsed;
    el('panel').disabled = false;
    const report = model.holdout;
    el('status').textContent = 'Artifact loaded locally. Source metadata matches the reviewed release list; metrics come from your file.';
    el('report').textContent = `Reported holdout: ${model.test_n} accounts · average precision ${report.average_precision.toFixed(3)} vs ${report.prevalence_baseline_ap.toFixed(3)} baseline · ROC AUC ${report.roc_auc.toFixed(3)}.`;
  } catch {
    if (version !== selected) return;
    el('status').textContent = 'Could not load the file. Choose a v2 artifact whose source matches a reviewed release.';
  }
});
el('form').addEventListener('submit', event => {
  event.preventDefault();
  if (!model) return;
  el('terms').replaceChildren();
  try {
    const values = {logs_30d:el('logs').valueAsNumber, active_days_30d:el('days').valueAsNumber, days_since_last_log:el('since').valueAsNumber};
    const result = score(model, values);
    el('result').textContent = `${(100*result.probability).toFixed(1)}% estimated 90-day churn probability (local artifact; not a business decision).`;
    for (const part of result.parts) {
      const li = document.createElement('li');
      li.textContent = `${part.name}: ${part.contribution.toFixed(3)} log-odds relative to the training mean`;
      el('terms').append(li);
    }
  } catch (error) {
    el('result').textContent = error.message;
  }
});
