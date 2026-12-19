import test from 'node:test';
import assert from 'node:assert/strict';
import {parseModel, score} from './risk.mjs';

// Arithmetic and input-validation fixture, never a reported or deployed fit.
const artifact = {artifact_version:2, observation_days:30, target_days:90, train_n:100, test_n:40,
 source:{doi:'https://doi.org/10.6084/m9.figshare.28114247.v2',release_version:2,audit_id:'fixture',
  review_record:'Synthetic test only',outcomes_observed_through_utc:'2024-01-01T00:00:00Z',
  sha256:Object.fromEntries(['archive','subscriptions','activity','coverage'].map(key=>[key,'a'.repeat(64)]))}, intercept:-1,
 holdout:{average_precision:.4,prevalence_baseline_ap:.3,roc_auc:.65,brier:.2,constant_training_rate_brier:.23},
 features:[{name:'logs_30d',mean:3,scale:2,coefficient:-.2},{name:'active_days_30d',mean:2,scale:1,coefficient:-.3},{name:'days_since_last_log',mean:10,scale:5,coefficient:.1}]};
const reviewed = {fixture: artifact.source};
const parse = raw => parseModel(raw, reviewed);
test('log-odds contributions reproduce score at reference and changed input', () => {
 const m = parse(artifact);
 assert.equal(score(m,{logs_30d:3,active_days_30d:2,days_since_last_log:10}).logit,-1);
 const result=score(m,{logs_30d:5,active_days_30d:3,days_since_last_log:5});
 assert.ok(Math.abs(result.logit-(-1.6))<1e-10 && result.probability > 0 && result.probability < .5);
});
test('malformed or incomplete artifact does not unlock scoring', () => {
 assert.throws(()=>parse({...artifact, features:[]}));
 assert.throws(()=>parse({...artifact, source:'https://example.com/'}));
 assert.throws(()=>parse({...artifact, artifact_version:1}));
 assert.throws(()=>parse({...artifact, source:{...artifact.source,sha256:{...artifact.source.sha256,coverage:'missing'}}}));
 assert.throws(()=>parse({...artifact, holdout:{...artifact.holdout, brier:2}}));
 assert.throws(()=>parse({...artifact, features:artifact.features.map(f=>({...f,mean:Infinity}))}));
});
test('reject impossible activity combinations and accept zero activity', () => {
 const m=parse(artifact);
 for(const x of [[1,2,10],[1,0,10],[0,0,29],[2,2,30],[1,1,-1],[2.1,1,10]]) {
  assert.throws(()=>score(m,{logs_30d:x[0],active_days_30d:x[1],days_since_last_log:x[2]}));
 }
 assert.ok(Number.isFinite(score(m,{logs_30d:0,active_days_30d:0,days_since_last_log:30}).probability));
});

test('source metadata must match a reviewed record; a DOI and plausible hashes are not enough', () => {
 assert.throws(()=>parseModel(artifact, {}));
 assert.throws(()=>parse({...artifact, source:{...artifact.source, audit_id:'unreviewed'}}));
 assert.throws(()=>parse({...artifact, source:{...artifact.source, sha256:{...artifact.source.sha256, activity:'b'.repeat(64)}}}));
 assert.throws(()=>parse({...artifact, source:{...artifact.source, outcomes_observed_through_utc:'2025-01-01T00:00:00Z'}}));
});

test('scores first-instant activity emitted by the trainer at 30 days', () => {
 const model = parse(artifact);
 for (const count of [1, 2]) {
  assert.ok(Number.isFinite(score(model, {
   logs_30d:count, active_days_30d:1, days_since_last_log:30
  }).probability));
 }
});
