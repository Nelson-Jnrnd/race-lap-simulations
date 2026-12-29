// Runs the Python simulation away from the page, so that the page never freezes.
import { loadPyodide } from './pyodide/pyodide.mjs';

// Some hosts don't serve archives. The same version of Python then comes from its public address
const PUBLIC = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';
const post = (message) => self.postMessage(message);

async function start() {
  post({ step: 'Chargement de Python' });
  const [python, model] = await Promise.all([loadPython(), fetch('./model.json').then(read).then((data) => JSON.parse(new TextDecoder().decode(data)))]);
  post({ step: 'Chargement de la simulation' });
  for (const [path, text] of Object.entries(model)) {
    python.FS.mkdirTree(`/model/${path}`.replace(/\/[^/]*$/, ''));
    python.FS.writeFile(`/model/${path}`, text);
  }
  python.runPython(`
import json, sys
sys.path.insert(0, '/model')
from app import workshop

def call(name, arguments):
    return json.dumps(getattr(workshop, name)(*json.loads(arguments)))
`);
  return python.globals.get('call');
}

async function loadPython() {
  const numpy = await fetch('./pyodide/numpy.whl').then(read).catch(() => null);
  if (numpy) {
    const python = await loadPyodide({ indexURL: new URL('./pyodide/', self.location.href).href });
    python.unpackArchive(numpy, 'whl');
    return python;
  }
  const python = await loadPyodide({ indexURL: PUBLIC });
  await python.loadPackage('numpy');
  return python;
}

async function read(response) {
  if (!response.ok) throw new Error(`${response.url} : ${response.status}`);
  return response.arrayBuffer();
}

const ready = start();
ready.then(() => post({ ready: true }), (error) => post({ failed: String(error.message || error) }));

self.onmessage = async ({ data }) => {
  try {
    const call = await ready;
    post({ id: data.id, result: JSON.parse(call(data.name, JSON.stringify(data.args))) });
  } catch (error) {
    post({ id: data.id, error: String(error.message || error) });
  }
};
