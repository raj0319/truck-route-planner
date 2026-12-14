const dateTime = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

const shortTime = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })

export const formatDateTime = (unix: number) => dateTime.format(unix * 1000)
export const formatTime = (unix: number) => shortTime.format(unix * 1000)

export function formatDuration(hours: number) {
  const h = Math.floor(hours)
  const m = Math.round((hours - h) * 60)
  if (m === 60) return `${h + 1}h 00m`
  return `${h}h ${String(m).padStart(2, '0')}m`
}

export const formatMiles = (mi: number) => `${Math.round(mi).toLocaleString()} mi`

export const formatLoad = (lb: number) => `${lb.toLocaleString()} lb`

/** Value for <input type="datetime-local"> in the browser's timezone. */
export function toLocalInput(date: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

export function nextHour(offsetHours = 1) {
  const d = new Date()
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + offsetHours)
  return d
}
