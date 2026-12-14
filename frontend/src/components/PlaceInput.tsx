import { useEffect, useId, useState } from 'react'
import { searchPlaces, type Place } from '../lib/api'

type Props = {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  placeholder?: string
}

export default function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [results, setResults] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [loading, setLoading] = useState(false)
  // What the user typed. Separate from `text` so picking a place doesn't trigger a search.
  const [query, setQuery] = useState('')
  const [shownValue, setShownValue] = useState(value)

  // The parent can change the place (swap button), so mirror it into the text box.
  if (value !== shownValue) {
    setShownValue(value)
    if (value) setText(value.label)
  }

  useEffect(() => {
    const q = query.trim()
    if (q.length < 3) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setLoading(true)
      searchPlaces(q, controller.signal)
        .then((r) => {
          setResults(r)
          setActive(0)
          setOpen(true)
        })
        .catch(() => setResults([]))
        .finally(() => setLoading(false))
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const choose = (place: Place) => {
    onChange(place)
    setOpen(false)
    setResults([])
  }

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || !results.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % results.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a - 1 + results.length) % results.length)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      choose(results[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="field place-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        onChange={(e) => {
          setText(e.target.value)
          setQuery(e.target.value)
          if (e.target.value.trim().length < 3) setResults([])
          if (value) onChange(null)
        }}
        onFocus={() => results.length && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={onKeyDown}
      />
      {loading && <span className="field-spinner" aria-hidden />}
      {open && results.length > 0 && (
        <ul className="suggestions" id={`${id}-list`} role="listbox">
          {results.map((place, i) => (
            <li
              key={`${place.lat},${place.lon}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : undefined}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(place)
              }}
              onMouseEnter={() => setActive(i)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
