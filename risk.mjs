export const names = {logs_30d: 'Activity records', active_days_30d: 'Active observation days', days_since_last_log: 'Days since last activity'};
const sha = /^[0-9a-f]{64}$/;
const roles = ['archive','subscriptions','activity','coverage'];
const sourceOkay = s => s?.doi === 'https://doi.org/10.6084/m9.figshare.28114247.v2' &&
  s.release_version === 2 && typeof s.audit_id === 'string' && s.audit_id.length > 0 &&
  typeof s.review_record === 'string' && s.review_record.length > 0 &&
  typeof s.outcomes_observed_through_utc === 'string' &&
  Number.isFinite(Date.parse(s.outcomes_observed_through_utc)) &&
  s.sha256 && roles.every(role => typeof s.sha256[role] === 'string' && s.sha256[role].length === 64 && sha.test(s.sha256[role]));
const matchesReview = (source, registry) => {
  const record = registry && Object.hasOwn(registry, source.audit_id) ? registry[source.audit_id] : null;
  return sourceOkay({...record, audit_id: source.audit_id}) &&
    record.doi === source.doi && record.release_version === source.release_version &&
    record.review_record === source.review_record &&
    Date.parse(record.outcomes_observed_through_utc) === Date.parse(source.outcomes_observed_through_utc) &&
    roles.every(role => record.sha256[role] === source.sha256[role]);
};
export function parseModel(raw, reviewed) {
  const expected = Object.keys(names);
  if (raw?.artifact_version !== 2 || raw.observation_days !== 30 || raw.target_days !== 90 ||
      !sourceOkay(raw.source) || !matchesReview(raw.source, reviewed) ||
      !Number.isFinite(raw.intercept) || Math.abs(raw.intercept) > 100 ||
      !Number.isInteger(raw.train_n) || !Number.isInteger(raw.test_n) ||
      raw.train_n < 30 || raw.test_n < 30 || !Array.isArray(raw.features) ||
      raw.features.length !== expected.length ||
      !expected.every(name => raw.features.filter(f => f?.name === name).length === 1) ||
      !raw.features.every(f => Number.isFinite(f.mean) && Number.isFinite(f.scale) &&
        f.scale > 0 && Number.isFinite(f.coefficient)) ||
      !['average_precision','prevalence_baseline_ap','roc_auc','brier','constant_training_rate_brier'].every(key =>
        Number.isFinite(raw.holdout?.[key]) && raw.holdout[key] >= 0 && raw.holdout[key] <= 1)
  ) throw new TypeError('Choose a valid JSON artifact exported by the local training script.');
  return raw;
}
export function score(model, {logs_30d: logs, active_days_30d: days, days_since_last_log: since}) {
  // Activity at subscription start is inside [start, start + 30 days).
  // If the most recent record is exactly 30 days old, all records are on day one.
  if (!Number.isInteger(logs) || logs < 0 || logs > 1_000_000 || !Number.isInteger(days) ||
      days < 0 || days > Math.min(30,logs) || !Number.isFinite(since) || since < 0 || since > 30 ||
      (logs === 0 ? since !== 30 : days === 0 || (since === 30 && days !== 1))) throw new TypeError('Check for consistent first-month activity.');
  const values = {logs_30d:logs, active_days_30d:days, days_since_last_log:since};
  const parts = model.features.map(f => ({name:names[f.name], contribution:(values[f.name]-f.mean)/f.scale*f.coefficient}));
  if (parts.some(p => !Number.isFinite(p.contribution))) throw new TypeError('This artifact cannot score the example.');
  const logit = parts.reduce((sum,p) => sum + p.contribution, model.intercept);
  if (!Number.isFinite(logit)) throw new TypeError('This artifact cannot score the example.');
  return {probability: 1 / (1 + Math.exp(-logit)), parts, logit};
}
