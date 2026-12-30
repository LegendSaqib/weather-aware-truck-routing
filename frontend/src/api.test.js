import { afterEach, expect, it, vi } from 'vitest'
import { planTrip } from './api.js'

const respond = (status, body) =>
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body, { status })))

afterEach(() => vi.unstubAllGlobals())

it('turns nested field errors into text', async () => {
  const fields = { origin: { lat: ['Too large.', 'Second.'] }, departure: ['In the past.'], load_lb: [] }
  respond(400, JSON.stringify({ error: { message: 'Check the highlighted fields.', fields } }))
  await expect(planTrip({})).rejects.toMatchObject({
    message: 'Check the highlighted fields.',
    fields: { origin: 'Too large.', departure: 'In the past.', load_lb: 'Check this field.' },
  })
})

it('explains an unreadable answer', async () => {
  respond(502, '<html>Bad gateway</html>')
  await expect(planTrip({})).rejects.toMatchObject({
    message: 'The server had a problem. Try again shortly.',
    fields: {},
  })
})
