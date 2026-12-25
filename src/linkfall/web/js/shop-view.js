// Draws the machine shop page. Every string goes in as text, never as markup: the customer's
// words and a model's words stay words (ASVS 3.2.2).
import { byId, clear, h, keepFocus, setText } from './dom.js';
import {
  canWork, chipText, crewHelp, decisionModel, inboxRows, outcome, progress, quoteModel, received,
  selectedCard, shopFacts, stepRows, subject,
} from './shop-model.js';

function factList(element, rows) {
  clear(element);
  for (const row of rows) element.append(h('div', { class: 'fact' }, h('dt', {}, row.label), h('dd', {}, row.text)));
}

function renderForm(state) {
  const modelUp = state.health?.model === 'up';
  setText(byId('shop-crew-help'), crewHelp(state.health?.model));
  document.querySelector('input[name="crew"][value="model"]').disabled = !modelUp;
  for (const radio of document.querySelectorAll('input[name="crew"]')) radio.checked = radio.value === state.crew;
  const start = byId('start-shop');
  start.disabled = state.starting;
  setText(start, state.run ? 'Start a new sitting' : 'Open the inbox');
  setText(byId('shop-error'), state.error);
}

function renderInbox(rows, onPick) {
  const list = byId('shop-inbox');
  keepFocus(list, () => {
    clear(list);
    for (const row of rows) {
      const button = h('button', { type: 'button', class: 'inbox-item', 'data-key': row.id, 'data-tone': row.tone, 'aria-pressed': row.selected },
        h('b', {}, row.subject), h('span', { class: 'chip-sm' }, row.status), h('small', {}, row.id));
      button.addEventListener('click', () => onPick(row.id));
      list.append(h('li', {}, button));
    }
  }, 'h-inbox');
}

function renderRequest(card, busy) {
  byId('shop-empty').hidden = Boolean(card);
  byId('shop-request').hidden = !card;
  if (!card) return;
  setText(byId('shop-subject'), subject(card));
  setText(byId('shop-received'), received(card));
  setText(byId('shop-text'), card.rfq_text);
  setText(byId('shop-drawing'), card.drawing_notes ?? 'No drawing notes came with this request.');
  const work = byId('work-rfq');
  work.hidden = card.status !== 'new';
  work.disabled = !canWork(card, busy);
  setText(work, busy ? 'Working' : 'Work this request');
}

function stepNode(row) {
  const item = h('li', { class: 'step', 'data-by': row.by, 'data-ok': row.ok },
    h('h3', {}, row.title), h('span', { class: 'step-by' }, row.ok ? row.who : `${row.who}: not usable`), h('p', {}, row.text));
  if (row.flag) item.append(h('p', { class: 'step-flag' }, row.flag));
  if (row.facts.length > 0) {
    const list = h('dl', { class: 'facts' });
    factList(list, row.facts);
    item.append(list);
  }
  return item;
}

function renderWorked(card) {
  const result = outcome(card);
  byId('shop-worked').hidden = !result;
  if (!result) return;
  const steps = byId('shop-steps');
  clear(steps);
  steps.append(...stepRows(card).map(stepNode));
  byId('shop-outcome').setAttribute('data-tone', result.tone);
  setText(byId('shop-route'), result.head);
  setText(byId('shop-reason'), result.reason);
  setText(byId('shop-actions'), result.actions);
}

function renderQuote(card) {
  const quote = quoteModel(card);
  byId('shop-quote').hidden = !quote;
  if (!quote) return;
  const body = byId('shop-quote-body');
  clear(body);
  for (const line of quote.lines) {
    body.append(h('tr', {}, h('th', { scope: 'row', class: 'num' }, line.quantity), h('td', { class: 'num' }, line.each), h('td', { class: 'num' }, line.total)));
  }
  factList(byId('shop-basis'), quote.basis);
  const jobs = byId('shop-jobs-body');
  clear(jobs);
  for (const job of quote.jobs) jobs.append(h('tr', {}, h('th', { scope: 'row' }, job.id), h('td', {}, job.part), h('td', {}, job.ran)));
}

function renderDecision(card, state) {
  const model = decisionModel(card, state.busy);
  byId('shop-decision').hidden = !model;
  if (!model) return;
  setText(byId('shop-decision-text'), model.text);
  for (const id of ['approve-rfq', 'reject-rfq']) {
    byId(id).hidden = card.status !== 'held';
    byId(id).disabled = !model.canDecide;
  }
  setText(byId('shop-decision-error'), state.decisionError);
}

export function renderShop(state, onPick) {
  const card = selectedCard(state.run, state.selected);
  const banner = byId('shop-banner');
  banner.hidden = state.reachable;
  setText(byId('shop-banner-text'), state.reachable ? '' : 'The server could not be reached. Try again in a moment.');
  setText(byId('shop-chip'), chipText(state.run));
  renderForm(state);
  setText(byId('shop-progress'), progress(state.run));
  renderInbox(inboxRows(state.run, state.selected), onPick);
  factList(byId('shop-facts'), shopFacts(state.run?.shop));
  renderRequest(card, state.busy);
  renderWorked(card);
  renderQuote(card);
  renderDecision(card, state);
}
