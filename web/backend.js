// Takes the place of the backend of the page if there is no server. Python runs in workers of this browser instead, so
// that the page doesn't stop while they are busy. There are no files.

// Every worker has a Python of its own, which takes memory. Leave something for the browser, too.
const MOST = 4
const asked = Number(new URLSearchParams(location.search).get('workers'))
const COUNT = asked || Math.max(1, Math.min(MOST, (navigator.hardwareConcurrency || 2) - 1))

const idle = []
// What nobody has started with yet. Those that are quick are ahead of what is only a part of something large.
const quick = []
const parts = []
let alive = 0

// How long everything took, for whoever is curious
export const times = []
window.explorerTimes = times

function share() {
  // Give everyone something to do
  while (idle.length && (quick.length || parts.length)) {
    const worker = idle.pop()
    worker.job = quick.shift() || parts.shift()
    worker.postMessage(worker.job.request)
  }
}

function hire() {
  const worker = new Worker(new URL('./worker.js', import.meta.url), {type: 'module'})
  alive += 1
  const quit = problem => {
    alive -= 1
    worker.terminate()
    worker.job?.reject(new Error(problem))
    if (!alive) {
      // Otherwise, the others can do it
      [...quick.splice(0), ...parts.splice(0)].forEach(job => job.reject(new Error(problem)))
    }
  }
  worker.onerror = e => quit(e.message || 'Python could not be started')
  worker.onmessage = ({data: {started, failed, result, error}}) => {
    if (failed) {
      quit(failed)
      return
    }
    if (started) {
      times.push({path: 'start', at: performance.now(), ...started})
    } else {
      const {resolve, reject} = worker.job
      worker.job = null
      if (error) {
        reject(new Error(error))
      } else {
        resolve(result)
      }
    }
    idle.push(worker)
    share()
  }
}

for (let i = 0; i < COUNT; i++) {
  hire()
}

const send = (queue, request) => new Promise((resolve, reject) => {
  queue.push({request, resolve, reject})
  share()
})

async function timed(path, work) {
  const since = performance.now()
  const result = await work
  times.push({path, waited: performance.now() - since})
  return result
}

export const ask = async (path, body = null) => path === '/describe' ? [] :
  JSON.parse(await timed(path, send(quick, {path, body: JSON.stringify(body), part: 0, parts: 1})))

export const begins = async () => ({...await ask('/info'), files: [], first: '', folder: ''})

export async function numbers(path, body) {
  // Some parts take longer than others, so have more of them than there are workers
  const count = COUNT > 1 ? COUNT * 2 : 1
  const text = JSON.stringify(body)
  const all = Array.from({length: count}, (_, part) => send(parts, {path, body: text, part, parts: count}))
  const found = await timed(path, Promise.all(all))
  // Each has positions, followed by colors, and so does all of it
  const pieces = [
    ...found.map(({numbers: buffer, split}) => new Uint8Array(buffer, 0, split)),
    ...found.map(({numbers: buffer, split}) => new Uint8Array(buffer, split))
  ]
  const result = new Uint8Array(pieces.reduce((sum, {length}) => sum + length, 0))
  let at = 0
  for (const piece of pieces) {
    result.set(piece, at)
    at += piece.length
  }
  return new Float32Array(result.buffer)
}
