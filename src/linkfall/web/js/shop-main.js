// Wires the machine shop page: health, a sitting at the owner's desk, working a request and
// recording the owner's decision. Each action is one request and one answer; nothing streams.
import { ApiError, createApi } from './api.js';
import { pickBackend } from './backend.js';
import { byId, setText } from './dom.js';
import { describeError } from './errors.js';
import { announcement, runIdFromHash, selectedCard, withCard } from './shop-model.js';
import { renderShop } from './shop-view.js';
import { createStore } from './store.js';

const backend = await pickBackend();
const api = createApi(backend.fetchFn);
const store = createStore({
  health: null, reachable: true, crew: 'scripted', run: null, selected: null,
  starting: false, busy: false, error: '', decisionError: '',
});

const unreachable = (error) => error instanceof ApiError && error.status === 0;
const announce = (text) => setText(byId('shop-announce'), text);

function fail(error, key = 'error') {
  store.set({ reachable: !unreachable(error), [key]: describeError(error) });
}

async function loadHealth() {
  try {
    const health = await api.health();
    store.set({ health, reachable: true, crew: health.model === 'up' ? 'model' : 'scripted' });
  } catch (error) {
    store.set({ reachable: !unreachable(error) });
  }
}

function open(run) {
  store.set({ run, selected: run.rfqs[0]?.id ?? null, error: '', decisionError: '', reachable: true });
  globalThis.history.replaceState(null, '', `#run=${run.run_id}`);
}

async function start(event) {
  event.preventDefault();
  store.set({ starting: true, error: '' });
  try {
    open(await api.createShopRun({ crew: store.get().crew }));
    announce('The inbox is open. Pick a request, then ask the shop to work it.');
    byId('h-inbox').focus();
  } catch (error) {
    fail(error);
  } finally {
    store.set({ starting: false });
  }
}

// A reload comes back to the sitting named in the address. The hosted copy keeps its log in
// the tab, so there a reload starts fresh and says so.
async function resume() {
  const runId = runIdFromHash(globalThis.location.hash);
  if (!runId) return;
  try {
    open(await api.getShopRun(runId));
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) store.set({ error: 'That sitting is gone. Open the inbox to start a new one.' });
    else fail(error);
  }
}

async function act(call, errorKey, focusId) {
  const { run, selected } = store.get();
  if (!run || !selected || store.get().busy) return;
  store.set({ busy: true, error: '', decisionError: '' });
  try {
    const card = await call(run.run_id, selected);
    store.set({ run: withCard(store.get().run, card), reachable: true });
    announce(announcement(card));
    byId(focusId).focus(); // the button just pressed is hidden now; keep the keyboard on the page
  } catch (error) {
    fail(error, errorKey);
  } finally {
    store.set({ busy: false });
  }
}

function pick(id) {
  store.set({ selected: id, decisionError: '' });
  const card = selectedCard(store.get().run, id);
  if (card) announce(`${card.id} is open.`);
}

function init() {
  byId('shop-form').addEventListener('submit', start);
  for (const radio of document.querySelectorAll('input[name="crew"]')) {
    radio.addEventListener('change', () => radio.checked && store.set({ crew: radio.value }));
  }
  byId('h-inbox').setAttribute('tabindex', '-1');
  byId('work-rfq').addEventListener('click', () => act(api.workRfq, 'error', 'h-trace'));
  byId('approve-rfq').addEventListener('click', () => act((run, rfq) => api.decideRfq(run, rfq, 'approve'), 'decisionError', 'h-request'));
  byId('reject-rfq').addEventListener('click', () => act((run, rfq) => api.decideRfq(run, rfq, 'reject'), 'decisionError', 'h-request'));
  store.subscribe((state) => renderShop(state, pick));
  renderShop(store.get(), pick);
  loadHealth().then(resume);
}

init();
