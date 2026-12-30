const BASE_URL = import.meta.env.VITE_API_URL ?? ''

export class ApiError extends Error {
  constructor(message, fields = {}) {
    super(message)
    this.fields = fields
  }
}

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
      data?.error?.fields,
    )
  }
  return data
}

export const searchPlaces = (query, signal) =>
  request(`/places/?q=${encodeURIComponent(query)}`, { signal }).then((data) => data.places)

export const planTrip = (trip, signal) => request('/trips/', { body: trip, signal })

export const fetchHeatmap = (query, signal) => request('/heatmap/', { body: query, signal })
