const BASE_URL = import.meta.env.VITE_API_URL ?? ''

export class ApiError extends Error {
  constructor(message, fields = {}) {
    super(message)
    this.fields = fields
  }
}

/** The first message in a field's errors, which may be nested, as in {lat: ['...']}. */
const firstMessage = (errors) =>
  errors && typeof errors === 'object' ? firstMessage(Object.values(errors)[0]) : String(errors ?? 'Check this field.')

const fieldMessages = (fields = {}) =>
  Object.fromEntries(Object.entries(fields).map(([name, errors]) => [name, firstMessage(errors)]))

async function request(path, { body, signal } = {}) {
  let response
  try {
    response = await fetch(`${BASE_URL}/api${path}`, {
      method: body ? 'POST' : 'GET',
      headers: body && { 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('The server could not be reached. Check your connection and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new ApiError(
      data?.error?.message ?? 'The server had a problem. Try again shortly.',
      fieldMessages(data?.error?.fields),
    )
  }
  return data
}

export const searchPlaces = (query, signal) =>
  request(`/places/?q=${encodeURIComponent(query)}`, { signal }).then((data) => data.places)

export const planTrip = (trip, signal) => request('/trips/', { body: trip, signal })

export const fetchHeatmap = (query, signal) => request('/heatmap/', { body: query, signal })
