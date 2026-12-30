// Runs the Python side of ColorAide Explorer, answering one request after the other. There can be several of these.

import {loadPyodide} from 'https://cdn.jsdelivr.net/npm/pyodide@314.0.8/pyodide.mjs'

const CODE = `
import json, sys
sys.path.insert(0, '/explorer')
from coloraide_explorer import answers
from coloraide_explorer.fields import SceneError

def answer(path, body, part, parts):
    share = answers.Share(part, parts)
    try:
        found = answers.info() if path == '/info' else answers.answer(path, json.loads(body), share)
    except SceneError as e:
        return None, str(e), 0
    except Exception as e:
        return None, f'{type(e).__name__}: {e}', 0
    if found is None:
        return None, 'This only works with a server', 0
    return found if isinstance(found, bytes) else json.dumps(found), None, share.split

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
  // eslint-disable-next-line no-underscore-dangle
  const memory = pyodide._module.HEAPU8.length / 2 ** 20
  postMessage({started: {python: loaded - begun, imports: ready - loaded, total: ready - begun, memory}})
  return answer
}

const ready = start()
ready.catch(e => postMessage({failed: `Python could not be started: ${e.message}`}))

onmessage = async ({data: {path, body, part, parts}}) => {
  const answer = await ready
  try {
    const found = answer(path, body, part, parts)
    const [result, error, split] = found.toJs()
    found.destroy()
    // Numbers are a copy that nobody else needs
    const numbers = result instanceof Uint8Array ? result.slice().buffer : null
    postMessage({result: numbers ? {numbers, split} : result, error}, numbers ? [numbers] : [])
  } catch (e) {
    postMessage({error: e.message})
  }
}
