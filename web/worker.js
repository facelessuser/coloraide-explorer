// Runs the Python side of ColorAide Explorer, answering one request after the other

import {loadPyodide} from 'https://cdn.jsdelivr.net/npm/pyodide@314.0.8/pyodide.mjs'

const CODE = `
import json, sys
sys.path.insert(0, '/explorer')
from coloraide_explorer import answers
from coloraide_explorer.fields import SceneError

models = answers.Alone()

def answer(path, body):
    try:
        found = answers.info() if path == '/info' else answers.answer(path, json.loads(body), models)
    except SceneError as e:
        return None, str(e)
    except Exception as e:
        return None, f'{type(e).__name__}: {e}'
    if found is None:
        return None, 'This only works with a server'
    return found if isinstance(found, bytes) else json.dumps(found), None

answer
`

async function start() {
  const begun = performance.now()
  const [pyodide, archive] = await Promise.all([
    loadPyodide(),
    fetch(new URL('./python.zip', import.meta.url)).then(r => r.arrayBuffer())
  ])
  const loaded = performance.now()
  pyodide.unpackArchive(archive, 'zip', {extractDir: '/explorer'})
  const answer = pyodide.runPython(CODE)
  const ready = performance.now()
  postMessage({started: {python: loaded - begun, imports: ready - loaded, total: ready - begun}})
  return answer
}

const ready = start()

onmessage = async ({data: {id, path, body}}) => {
  try {
    const answer = await ready
    const begun = performance.now()
    const found = answer(path, body)
    const [result, error] = found.toJs()
    found.destroy()
    const took = performance.now() - begun
    // Numbers are a copy that nobody else needs
    const numbers = result instanceof Uint8Array ? result.slice().buffer : null
    postMessage({id, result: numbers || result, error, took}, numbers ? [numbers] : [])
  } catch (e) {
    postMessage({id, error: `Python could not be started: ${e.message}`})
  }
}
