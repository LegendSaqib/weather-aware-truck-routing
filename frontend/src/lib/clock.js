/**
 * The forecast hour shown on the map, kept outside React state.
 *
 * During playback it changes on every frame. The map subscribes directly and
 * only the slider re-renders, so the rest of the page is never touched.
 */
export const LAST_HOUR = 48
const HOURS_PER_SECOND = 4

export function createClock() {
  let state = { hour: 0, playing: false }
  let frame = 0
  let previous = 0
  const listeners = new Set()

  const update = (patch) => {
    state = { ...state, ...patch }
    listeners.forEach((listener) => listener())
  }

  const tick = (now) => {
    const hour = Math.min(state.hour + ((now - previous) / 1000) * HOURS_PER_SECOND, LAST_HOUR)
    previous = now
    update({ hour, playing: hour < LAST_HOUR })
    if (state.playing) frame = requestAnimationFrame(tick)
  }

  const pause = () => {
    cancelAnimationFrame(frame)
    if (state.playing) update({ playing: false })
  }

  return {
    get: () => state,
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    seek(hour) {
      pause()
      update({ hour: Math.min(Math.max(hour, 0), LAST_HOUR) })
    },
    play() {
      if (state.playing) return
      previous = performance.now()
      update({ playing: true, hour: state.hour >= LAST_HOUR ? 0 : state.hour })
      frame = requestAnimationFrame(tick)
    },
    pause,
  }
}
