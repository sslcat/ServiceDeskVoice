// Exercise the real Node desk over a loopback socket. All records live in memory.
import {once} from 'node:events'
import {createDesk, serve} from '../../app.mjs'

const desk = createDesk()
const server = serve(desk)
server.listen(0, '127.0.0.1')
await once(server, 'listening')
try {
  const response = await fetch(`http://127.0.0.1:${server.address().port}/api/turns`, {
    method: 'POST',
    headers: {'content-type': 'application/json'},
    body: JSON.stringify({event: 'demo-voice-17', text: 'Can a human help with equipment?'})
  })
  if (!response.ok) throw new Error(`Service desk returned ${response.status}`)
  const {event, intent} = await response.json()
  if (intent !== 'handoff') throw new Error('Expected a synthetic handoff')
  console.log(JSON.stringify({event, intent}))
} finally {
  server.close()
  desk.close()
}
