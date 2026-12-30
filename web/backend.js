// Takes the place of the backend of the page if there is no server. Python runs in a worker of this browser instead, so
// that the page doesn't stop while it is busy. There are no files.

const worker = new Worker(new URL('./worker.js', import.meta.url), {type: 'module'})
const waiting = new Map()
let count = 0

// How long everything took, for whoever is curious
export const times = []
window.explorerTimes = times

worker.onmessage = ({data: {id, result, error, took, started}}) => {
  if (started) {
    times.push({path: 'start', ...started})
    return
  }
  const {resolve, reject, path, since} = waiting.get(id)
  waiting.delete(id)
  times.push({path, took, waited: performance.now() - since})
  if (error) {
    reject(new Error(error))
  } else {
    resolve(result)
  }
}

worker.onerror = e => {
  waiting.forEach(({reject}) => reject(new Error(e.message || 'Python could not be started')))
  waiting.clear()
}

const send = (path, body = null) => new Promise((resolve, reject) => {
  count += 1
  waiting.set(count, {resolve, reject, path, since: performance.now()})
  worker.postMessage({id: count, path, body: JSON.stringify(body)})
})

export const begins = async () => ({...JSON.parse(await send('/info')), files: [], first: '', folder: ''})

export const ask = async (path, body) => path === '/describe' ? [] : JSON.parse(await send(path, body))

export const numbers = async (path, body) => new Float32Array(await send(path, body))
