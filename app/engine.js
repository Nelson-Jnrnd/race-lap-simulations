// Sends the questions of the page to the simulation, one at a time.
const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
const waiting = new Map();
let count = 0;

export const loading = { onStep: () => {} };
export const ready = new Promise((resolve, reject) => {
  worker.onerror = (event) => reject(new Error(event.message || 'le calcul n’a pas pu démarrer'));
  worker.onmessage = ({ data }) => {
    if (data.step) return loading.onStep(data.step);
    if (data.ready) return resolve();
    if (data.failed) return reject(new Error(data.failed));
    const { resolve: done, reject: fail } = waiting.get(data.id);
    waiting.delete(data.id);
    if (data.error) fail(new Error(data.error));
    else done(data.result);
  };
});

export function ask(name, ...args) {
  return new Promise((resolve, reject) => {
    waiting.set(++count, { resolve, reject });
    worker.postMessage({ id: count, name, args });
  });
}

// While a question is being answered, only the last of the new ones is kept: a slider sends many
export function latest(name, onResult, onError) {
  let busy = false;
  let next = null;
  return async function send(...args) {
    if (busy) { next = args; return; }
    busy = true;
    try {
      onResult(await ask(name, ...args), ...args);
    } catch (error) {
      onError(error);
    }
    busy = false;
    if (next) { const later = next; next = null; send(...later); }
  };
}
