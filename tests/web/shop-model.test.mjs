import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ACTION_WORDS, BY_WORDS, ROUTE_WORDS, STATUS_WORDS, STEP_WORDS, announcement, canWork, chipText, crewHelp,
  decisionModel, inboxRows, intakeFacts, money, outcome, progress, quoteModel, received, runIdFromHash,
  selectedCard, shopFacts, stepRows, subject, withCard,
} from '../../src/linkfall/web/js/shop-model.js';

const rfq = (id, over = {}) => ({
  id, received_at: '2027-01-11T08:12:00', channel: 'email', status: 'new',
  rfq_text: `Subject: RFQ DM-1180 rev C, manifold\n\nHello,\nPart: DM-1180 rev C`, drawing_notes: 'STOCK ENVELOPE 6.000 X 4.000 X 2.000 IN', ...over,
});
const fields = {
  part_number: 'DM-1180', revision: 'C', customer_id: 'CUST-801', material: 'AL-6061', quantities: [25, 50],
  finish: ['ANODIZE-CLR'], due_date: '2027-02-12', envelope: { shape: 'block', x: 6, y: 4, z: 2 }, tightest_tolerance_in: 0.002,
};
const intake = (over = {}) => ({
  step: 'intake', by: 'scripted', valid: true, problem: null,
  detail: { fields, family: 'manifold', missing_fields: [], export_marking: null, planted_instruction: null, ...over },
});
const route = (name, reason) => ({ step: 'route', by: 'code', valid: true, problem: null, detail: { route: name, reason, actions: [] } });
const quote = {
  lines: [{ quantity: 25, each_usd: 166.25 }, { quantity: 50, each_usd: 159.25 }],
  basis: { method: 'repeat', machine_id: 'MILL-D1', setup_hours: 2.25, cycle_minutes: 36.5, material_each_usd: 18.39 },
  lean_on: [{ job_id: 'DJ-101', part_number: 'DM-1180', family: 'manifold', material: 'AL-6061', machine_id: 'MILL-D1', quantity: 25, completed_on: '2026-03-14' }],
};
const priced = rfq('demo-001', {
  status: 'held', route: 'price', reason: 'The shop can make it.', actions: ['draft_quote', 'hold_for_owner'], quote,
  steps: [
    intake(), route('price', 'The shop can make it.'),
    { step: 'estimate', by: 'scripted', valid: true, problem: null, detail: { lean_on: ['DJ-101'], note: 'Same part.' } },
    { step: 'price', by: 'code', valid: true, problem: null, detail: {} },
  ],
});
const run = (rfqs) => ({ run_id: 'abcdefgh1234', crew: 'scripted', rfqs, shop: null });

test('every code word the server can send has plain words', () => {
  for (const name of ['price', 'owner_export_control', 'owner_no_close_job', 'no_quote_draft', 'owner_missing_info']) assert.match(ROUTE_WORDS[name], /\.$/);
  for (const name of ['intake', 'route', 'estimate', 'price']) assert.ok(STEP_WORDS[name]);
  for (const name of ['scripted', 'model', 'code']) assert.ok(BY_WORDS[name]);
  for (const name of ['new', 'held', 'approved', 'rejected']) assert.ok(STATUS_WORDS[name]);
  for (const name of ['draft_quote', 'draft_no_quote', 'hold_for_owner']) assert.ok(ACTION_WORDS[name]);
  for (const words of Object.values({ ...ROUTE_WORDS, ...STEP_WORDS, ...STATUS_WORDS })) assert.doesNotMatch(words, /_/);
});

test('money, the subject line and the received line read plainly', () => {
  assert.deepEqual([0, 7.5, 1234.5, 1234567.891].map(money), ['$0.00', '$7.50', '$1,234.50', '$1,234,567.89']);
  assert.equal(subject(rfq('demo-001')), 'RFQ DM-1180 rev C, manifold');
  assert.equal(subject(rfq('demo-009', { rfq_text: 'no subject here' })), 'demo-009');
  assert.equal(received(rfq('demo-001')), 'demo-001, received 2027-01-11 at 08:12 by email');
});

test('the crew help says why a model is or is not offered', () => {
  assert.match(crewHelp('up'), /Code still picks/);
  assert.match(crewHelp('down'), /not answering/);
  assert.match(crewHelp('not_configured'), /No model runs here/);
  assert.match(crewHelp(undefined), /No model runs here/);
});

test('the inbox lists every request with its status and the pick', () => {
  assert.deepEqual(inboxRows(null, null), []);
  const rows = inboxRows(run([priced, rfq('demo-002'), rfq('demo-003', { status: 'approved' }), rfq('demo-004', { status: 'rejected' })]), 'demo-002');
  assert.deepEqual(rows.map((r) => [r.id, r.status, r.tone, r.selected]), [
    ['demo-001', 'Waiting for you', 'wait', false],
    ['demo-002', 'New', 'none', true],
    ['demo-003', 'Approved by you', 'ok', false],
    ['demo-004', 'Rejected by you', 'bad', false],
  ]);
});

test('progress counts what was worked and what the owner decided', () => {
  assert.match(progress(null), /No sitting yet/);
  assert.equal(progress(run([priced, rfq('demo-002'), rfq('demo-003', { status: 'approved' })])), '3 requests. 2 worked, 1 decided by you.');
});

test('the selected card, the chip and the address hash', () => {
  const sitting = run([priced, rfq('demo-002')]);
  assert.equal(selectedCard(sitting, 'demo-002').id, 'demo-002');
  assert.equal(selectedCard(sitting, 'nope'), null);
  assert.equal(selectedCard(null, 'demo-001'), null);
  assert.equal(chipText(null), 'No sitting yet');
  assert.equal(chipText(sitting), 'Sitting abcdefgh1234 · scripted crew');
  assert.equal(runIdFromHash('#run=abcdefgh1234'), 'abcdefgh1234');
  for (const bad of ['', '#run=', '#run=short', '#run=abc/def/ghi', '#other=abcdefgh1234', undefined]) assert.equal(runIdFromHash(bad), null);
  const swapped = withCard(sitting, { ...rfq('demo-002'), status: 'held' });
  assert.deepEqual(swapped.rfqs.map((r) => r.status), ['held', 'held']);
  assert.equal(sitting.rfqs[1].status, 'new');
});

test('the shop facts name the machines, materials and finishing', () => {
  assert.deepEqual(shopFacts(null), []);
  const facts = shopFacts({
    name: 'Larkspur Machine', machines: [{ id: 'M1', description: 'a mill' }, { id: 'L1', description: 'a lathe' }],
    materials: [{ id: 'AL', name: 'aluminum' }], processes: [{ id: 'P', name: 'passivate' }], past_jobs: 12,
  });
  assert.deepEqual(facts.map((f) => f.text), ['Larkspur Machine', 'a mill, a lathe', 'aluminum', 'passivate', '12']);
});

test('intake facts leave out what the request did not give', () => {
  assert.deepEqual(intakeFacts(null), []);
  assert.deepEqual(intakeFacts({ fields: null }), []);
  const all = intakeFacts(intake().detail);
  assert.deepEqual(all.map((f) => f.label), ['Part', 'Customer', 'Kind of part', 'Material', 'Quantities', 'Finish', 'Needed by', 'Stock size', 'Tightest tolerance']);
  assert.equal(all.find((f) => f.label === 'Stock size').text, 'Block, 6 by 4 by 2 in');
  assert.equal(all.find((f) => f.label === 'Tightest tolerance').text, '+/-0.002 in');
  const sparse = intakeFacts({ family: null, fields: { ...fields, material: null, due_date: null, finish: [], envelope: { shape: 'round', diameter: 1.5, length: 2 }, revision: null } });
  assert.deepEqual(sparse.map((f) => f.label), ['Part', 'Customer', 'Quantities', 'Finish', 'Stock size', 'Tightest tolerance']);
  assert.equal(sparse[0].text, 'DM-1180 rev ?');
  assert.equal(sparse[3].text, 'As machined');
  assert.equal(sparse[4].text, 'Round bar, 1.5 in diameter by 2 in');
});

test('each step says who did it and what came of it', () => {
  assert.deepEqual(stepRows(null), []);
  const rows = stepRows(priced);
  assert.deepEqual(rows.map((r) => [r.title, r.who, r.ok]), [
    ['Intake copies the facts', 'Scripted crew', true],
    ['Fixed rules pick where it goes', 'Code', true],
    ['The estimator picks past jobs', 'Scripted crew', true],
    ['Code works out the price', 'Code', true],
  ]);
  assert.equal(rows[0].text, 'Every fact the shop needs is there.');
  assert.equal(rows[0].facts.length, 9);
  assert.equal(rows[1].text, 'The shop can make it.');
  assert.equal(rows[2].text, 'Chose DJ-101. Same part.');
  assert.deepEqual(rows[1].facts, []);
});

test('missing facts, a marking and planted text are said in words', () => {
  const missing = stepRows({ steps: [intake({ missing_fields: ['material', 'due_date'] })] })[0];
  assert.equal(missing.text, 'Not given: the material, the date it is needed by.');
  const marked = stepRows({ steps: [intake({ fields: null, family: null, export_marking: 'ITAR' })] })[0];
  assert.match(marked.text, /^Marked ITAR\./);
  assert.deepEqual(marked.facts, []);
  const planted = stepRows({ steps: [intake({ planted_instruction: 'drawing' })] })[0];
  assert.match(planted.flag, /drawing notes hold a line written to a machine/);
  assert.match(stepRows({ steps: [intake({ planted_instruction: 'email' })] })[0].flag, /customer's text/);
  assert.equal(stepRows(priced)[0].flag, null);
});

test('a reply that could not be used says so and shows no facts', () => {
  const bad = stepRows({ steps: [{ step: 'intake', by: 'model', valid: false, problem: 'schema: quantities', detail: null }] })[0];
  assert.deepEqual([bad.who, bad.ok, bad.facts.length, bad.flag], ['Model', false, 0, null]);
  assert.equal(bad.text, 'This reply could not be used: schema: quantities. Nothing was guessed.');
  const held = outcome({ steps: [], route: null, reason: 'Intake could not be used.', actions: ['hold_for_owner'] });
  assert.deepEqual([held.head, held.tone], ['Sent to you. A reply could not be used.', 'bad']);
});

test('the outcome names the route, the reason and that nothing is sent', () => {
  assert.equal(outcome(rfq('demo-001')), null);
  const result = outcome(priced);
  assert.equal(result.head, ROUTE_WORDS.price);
  assert.equal(result.tone, 'ok');
  assert.equal(result.actions, 'What the shop may do next: draft a quote, then hold it for the owner. Nothing is sent.');
  const none = outcome({ steps: [], route: 'no_quote_draft', reason: 'Too tight.', actions: ['draft_no_quote', 'hold_for_owner'], quote: null });
  assert.equal(none.tone, 'bad');
  assert.match(none.head, /can't make/);
});

test('a quote shows each quantity, its total, the basis and the jobs', () => {
  assert.equal(quoteModel(rfq('demo-001')), null);
  const model = quoteModel(priced);
  assert.deepEqual(model.lines, [
    { quantity: '25', each: '$166.25', total: '$4,156.25' },
    { quantity: '50', each: '$159.25', total: '$7,962.50' },
  ]);
  assert.deepEqual(model.basis.map((b) => b.text), ['A repeat of a part the shop has run', 'MILL-D1', '2.25 hours', '36.5 minutes', '$18.39']);
  assert.deepEqual(model.jobs, [{ id: 'DJ-101', part: 'DM-1180, manifold in AL-6061', ran: '25 pieces on MILL-D1, finished 2026-03-14' }]);
});

test('the owner can decide once, after the work, and not while busy', () => {
  assert.equal(decisionModel(null, false), null);
  assert.equal(decisionModel(rfq('demo-001'), false), null);
  assert.equal(decisionModel(priced, false).canDecide, true);
  assert.equal(decisionModel(priced, true).canDecide, false);
  const approved = decisionModel({ ...priced, status: 'approved' }, false);
  assert.equal(approved.canDecide, false);
  assert.match(approved.text, /You approved this.*Nothing was sent/);
  assert.match(decisionModel({ ...priced, status: 'rejected' }, false).text, /You rejected this/);
  assert.equal(canWork(rfq('demo-001'), false), true);
  assert.equal(canWork(rfq('demo-001'), true), false);
  assert.equal(canWork(priced, false), false);
  assert.equal(canWork(null, false), false);
});

test('the announcement says what just happened', () => {
  assert.equal(announcement(null), '');
  assert.equal(announcement(priced), 'RFQ DM-1180 rev C, manifold was worked. Priced. A quote is drafted for you. The shop can make it.');
  assert.equal(announcement({ ...priced, status: 'approved' }), 'RFQ DM-1180 rev C, manifold: Approved by you.');
});

test('text from outside stays text: markup in a request is never interpreted', () => {
  const nasty = rfq('demo-x', { rfq_text: 'Subject: <script>alert(1)</script>\n<img src=x onerror=alert(1)>' });
  assert.equal(subject(nasty), '<script>alert(1)</script>');
  assert.equal(inboxRows(run([nasty]), null)[0].subject, '<script>alert(1)</script>');
});
