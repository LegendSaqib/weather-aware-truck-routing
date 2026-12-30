const dateTime = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

const MINUTE = 60_000

export const formatDateTime = (value) => dateTime.format(new Date(value))

export function formatDuration(seconds) {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`
}

export const formatMiles = (miles) => `${Math.round(miles).toLocaleString()} mi`

export const routeName = (route) =>
  route.roads.length ? route.roads.join(' and ') : `Route ${route.rank}`

export const timeZoneName = () =>
  new Intl.DateTimeFormat(undefined, { timeZoneName: 'long' })
    .formatToParts(new Date())
    .find((part) => part.type === 'timeZoneName').value

/** Value for a datetime-local input, which expects local time without a zone. */
export function toLocalInputValue(date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * MINUTE)
  return local.toISOString().slice(0, 16)
}

export function nextFullHour(now = new Date()) {
  const next = new Date(now)
  next.setHours(next.getHours() + 1, 0, 0, 0)
  return next
}
