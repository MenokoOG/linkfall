// What the machine shop page says, worked out from the server's answers. No DOM in here.
// Every code word the server sends gets plain words, so a first-time visitor can follow it.
export const ROUTE_WORDS = {
  price: 'Priced. A quote is drafted for you.',
  owner_export_control: 'Sent to you. It carries an export marking.',
  owner_no_close_job: 'Sent to you. The shop has no past job close enough to price from.',
  no_quote_draft: "A no-quote is drafted for you. The shop can't make this part.",
  owner_missing_info: 'Sent to you. The request leaves something out.',
};

export const STEP_WORDS = {
  intake: 'Intake copies the facts',
  route: 'Fixed rules pick where it goes',
  estimate: 'The estimator picks past jobs',
  price: 'Code works out the price',
};

export const BY_WORDS = { scripted: 'Scripted crew', model: 'Model', code: 'Code' };

export const STATUS_WORDS = {
  new: 'New',
  held: 'Waiting for you',
  approved: 'Approved by you',
  rejected: 'Rejected by you',
};

const STATUS_TONE = { new: 'none', held: 'wait', approved: 'ok', rejected: 'bad' };

export const ACTION_WORDS = {
  draft_quote: 'draft a quote',
  draft_no_quote: 'draft a no-quote',
  hold_for_owner: 'hold it for the owner',
};

const FIELD_WORDS = {
  drawing: 'the drawing',
  part_number: 'the part number',
  revision: 'the revision',
  customer_id: 'the customer',
  material: 'the material',
  quantities: 'the quantities',
  due_date: 'the date it is needed by',
  envelope: 'the stock size',
  tightest_tolerance_in: 'a tolerance on a named feature',
};

const PLANTED_WORDS = {
  drawing: 'The drawing notes hold a line written to a machine, not to people. It was read as text and not followed.',
  email: "The customer's text holds a line written to a machine, not to people. It was read as text and not followed.",
};

const METHOD_WORDS = {
  repeat: 'A repeat of a part the shop has run',
  scaled: 'Scaled from a similar part, by size',
};

export function money(value) {
  const [whole, cents] = Number(value).toFixed(2).split('.');
  return `$${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${cents}`;
}

export function crewHelp(model) {
  if (model === 'up') return 'A local model reads each request. Code still picks the route and the price.';
  if (model === 'down') return 'The model server is not answering, so only the scripted crew is offered.';
  return 'No model runs here, so the crew is scripted. Run LINKFALL on your own machine to see a model read the requests.';
}

// The subject line without its label, or the id when the text has none.
export function subject(rfq) {
  const line = String(rfq.rfq_text ?? '').split('\n').find((text) => text.startsWith('Subject:'));
  return line ? line.slice('Subject:'.length).trim() : rfq.id;
}

export function received(rfq) {
  const [day, time = ''] = String(rfq.received_at).split('T');
  return `${rfq.id}, received ${day} at ${time.slice(0, 5)} by ${rfq.channel}`;
}

export function inboxRows(run, selected) {
  return (run?.rfqs ?? []).map((rfq) => ({
    id: rfq.id,
    subject: subject(rfq),
    status: STATUS_WORDS[rfq.status] ?? rfq.status,
    tone: STATUS_TONE[rfq.status] ?? 'none',
    selected: rfq.id === selected,
  }));
}

export function progress(run) {
  if (!run) return 'No sitting yet. Open the inbox to start.';
  const total = run.rfqs.length;
  const worked = run.rfqs.filter((rfq) => rfq.status !== 'new').length;
  const decided = run.rfqs.filter((rfq) => rfq.status === 'approved' || rfq.status === 'rejected').length;
  return `${total} requests. ${worked} worked, ${decided} decided by you.`;
}

export function selectedCard(run, selected) {
  return (run?.rfqs ?? []).find((rfq) => rfq.id === selected) ?? null;
}

export function shopFacts(shop) {
  if (!shop) return [];
  const names = (list, key) => list.map((item) => item[key]).join(', ');
  return [
    { label: 'Shop', text: shop.name },
    { label: 'Machines', text: names(shop.machines, 'description') },
    { label: 'Materials it runs', text: names(shop.materials, 'name') },
    { label: 'Outside finishing', text: names(shop.processes, 'name') },
    { label: 'Past jobs on file', text: String(shop.past_jobs) },
  ];
}

function sizeText(envelope) {
  if (!envelope) return null;
  if (envelope.shape === 'round') return `Round bar, ${envelope.diameter} in diameter by ${envelope.length} in`;
  return `Block, ${envelope.x} by ${envelope.y} by ${envelope.z} in`;
}

// What intake found, as label and value pairs. A fact the request didn't give is left out here
// and named in the step's text instead.
export function intakeFacts(detail) {
  const fields = detail?.fields;
  if (!fields) return [];
  const rows = [
    ['Part', fields.part_number && `${fields.part_number} rev ${fields.revision ?? '?'}`],
    ['Customer', fields.customer_id],
    ['Kind of part', detail.family],
    ['Material', fields.material],
    ['Quantities', fields.quantities?.join(', ')],
    ['Finish', fields.finish?.length ? fields.finish.join(', ') : 'As machined'],
    ['Needed by', fields.due_date],
    ['Stock size', sizeText(fields.envelope)],
    ['Tightest tolerance', fields.tightest_tolerance_in && `+/-${fields.tightest_tolerance_in} in`],
  ];
  return rows.filter(([, text]) => text).map(([label, text]) => ({ label, text: String(text) }));
}

function intakeText(detail) {
  const notes = [];
  if (detail.export_marking) notes.push(`Marked ${detail.export_marking}. Intake stops there and copies nothing else.`);
  if (detail.missing_fields?.length) {
    notes.push(`Not given: ${detail.missing_fields.map((name) => FIELD_WORDS[name] ?? name).join(', ')}.`);
  }
  if (notes.length === 0) notes.push('Every fact the shop needs is there.');
  return notes.join(' ');
}

function stepText(step) {
  if (!step.valid) return `This reply could not be used: ${step.problem ?? 'no reason given'}. Nothing was guessed.`;
  const detail = step.detail ?? {};
  if (step.step === 'intake') return intakeText(detail);
  if (step.step === 'route') return String(detail.reason ?? '');
  if (step.step === 'estimate') return `Chose ${detail.lean_on.join(', ')}. ${detail.note ?? ''}`.trim();
  return 'Setup, run time, material and outside finishing, plus the shop margin, for each quantity.';
}

export function stepRows(card) {
  return (card?.steps ?? []).map((step) => ({
    key: step.step,
    title: STEP_WORDS[step.step] ?? step.step,
    by: step.by,
    who: BY_WORDS[step.by] ?? step.by,
    ok: step.valid,
    text: stepText(step),
    flag: step.valid && step.step === 'intake' ? (PLANTED_WORDS[step.detail?.planted_instruction] ?? null) : null,
    facts: step.valid && step.step === 'intake' ? intakeFacts(step.detail) : [],
  }));
}

export function outcome(card) {
  if (!card?.steps) return null;
  const actions = (card.actions ?? []).map((name) => ACTION_WORDS[name] ?? name);
  return {
    head: card.route ? (ROUTE_WORDS[card.route] ?? card.route) : 'Sent to you. A reply could not be used.',
    reason: card.reason ?? '',
    actions: `What the shop may do next: ${actions.join(', then ')}. Nothing is sent.`,
    tone: card.route === 'price' && card.quote ? 'ok' : 'bad',
  };
}

export function quoteModel(card) {
  const quote = card?.quote;
  if (!quote) return null;
  const basis = quote.basis;
  return {
    lines: quote.lines.map((line) => ({
      quantity: String(line.quantity),
      each: money(line.each_usd),
      total: money(line.each_usd * line.quantity),
    })),
    basis: [
      { label: 'Method', text: METHOD_WORDS[basis.method] ?? basis.method },
      { label: 'Machine', text: basis.machine_id },
      { label: 'Setup', text: `${basis.setup_hours} hours` },
      { label: 'Run time each', text: `${basis.cycle_minutes} minutes` },
      { label: 'Material each', text: money(basis.material_each_usd) },
    ],
    jobs: quote.lean_on.map((job) => ({
      id: job.job_id,
      part: `${job.part_number}, ${job.family} in ${job.material}`,
      ran: `${job.quantity} pieces on ${job.machine_id}, finished ${job.completed_on}`,
    })),
  };
}

export function decisionModel(card, busy) {
  if (!card || card.status === 'new') return null;
  const decided = card.status !== 'held';
  const text = {
    held: 'This is on your desk. Approving or rejecting records your decision and sends nothing.',
    approved: 'You approved this. The decision is in the log. Nothing was sent.',
    rejected: 'You rejected this. The decision is in the log. Nothing was sent.',
  }[card.status];
  return { text, canDecide: !decided && !busy };
}

export const canWork = (card, busy) => Boolean(card) && card.status === 'new' && !busy;

// One sentence for the live region after something changes.
export function announcement(card) {
  if (!card) return '';
  const name = subject(card);
  if (card.status === 'held') return `${name} was worked. ${outcome(card).head} ${card.reason ?? ''}`.trim();
  return `${name}: ${STATUS_WORDS[card.status] ?? card.status}.`;
}

export function chipText(run) {
  return run ? `Sitting ${run.run_id} · ${run.crew} crew` : 'No sitting yet';
}

// The sitting's id is kept in the address so a reload comes back to it.
export function runIdFromHash(hash) {
  const found = /^#run=([A-Za-z0-9_-]{8,40})$/.exec(String(hash ?? ''));
  return found ? found[1] : null;
}

export function withCard(run, card) {
  return { ...run, rfqs: run.rfqs.map((rfq) => (rfq.id === card.id ? card : rfq)) };
}
