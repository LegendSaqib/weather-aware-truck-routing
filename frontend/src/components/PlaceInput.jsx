import { useEffect, useId, useRef, useState } from 'react'
import { searchPlaces } from '../api.js'

const SEARCH_DELAY_MS = 250

/** Text field that resolves to one of the places offered while typing. */
export default function PlaceInput({ label, placeholder, value, onChange, error }) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [places, setPlaces] = useState([])
  const [status, setStatus] = useState('closed') // closed | searching | open | failed
  const [active, setActive] = useState(0)
  const timer = useRef(0)
  const controller = useRef(null)

  const cancelSearch = () => {
    clearTimeout(timer.current)
    controller.current?.abort()
  }
  useEffect(() => cancelSearch, [])

  const search = (query) => {
    cancelSearch()
    if (query.trim().length < 2) {
      setStatus('closed')
      return
    }
    setStatus('searching')
    timer.current = setTimeout(async () => {
      const { signal } = (controller.current = new AbortController())
      try {
        const found = await searchPlaces(query, signal)
        if (signal.aborted) return
        setPlaces(found)
        setActive(0)
        setStatus('open')
      } catch {
        if (!signal.aborted) setStatus('failed')
      }
    }, SEARCH_DELAY_MS)
  }

  const choose = (place) => {
    cancelSearch()
    setText(place.label)
    setStatus('closed')
    onChange(place)
  }

  const handleKeyDown = (event) => {
    if (event.key === 'Escape') setStatus('closed')
    if (status !== 'open' || !places.length) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((active + step + places.length) % places.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      choose(places[active])
    }
  }

  const open = status === 'open' && places.length > 0
  const message = {
    searching: 'Searching…',
    failed: 'This search is not available right now. Try a city, or try again shortly.',
    open: places.length ? null : 'No places found. Try a city and state.',
  }[status]

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        autoComplete="off"
        placeholder={placeholder}
        value={text}
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-${active}` : undefined}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => {
          setText(event.target.value)
          onChange(null)
          search(event.target.value)
        }}
        onKeyDown={handleKeyDown}
        onBlur={() => {
          cancelSearch()
          setStatus('closed')
        }}
      />
      {open && (
        <ul className="popover" id={`${id}-list`} role="listbox" aria-label={label}>
          {places.map((place, index) => (
            <li
              key={place.label}
              id={`${id}-${index}`}
              role="option"
              aria-selected={index === active}
              // Keep focus in the input so blur does not close the list first.
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setActive(index)}
              onClick={() => choose(place)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {message && <p className="popover note" role="status">{message}</p>}
      {error && <p className="field-error" id={`${id}-error`}>{error}</p>}
    </div>
  )
}
