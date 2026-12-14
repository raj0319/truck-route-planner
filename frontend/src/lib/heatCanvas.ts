import L from 'leaflet'
import type { HeatCell } from './api'
import { scaleAlpha, scaleColor, type HeatLayer } from './risk'

/**
 * A single canvas drawn under the routes. Changing the hour only repaints the
 * canvas, there's no React render and no DOM churn, so the slider stays smooth
 * even with a few hundred cells. A CSS blur turns the grid into a soft field.
 */
export class HeatCanvasLayer extends L.Layer {
  private canvas: HTMLCanvasElement | null = null
  private cells: HeatCell[] = []
  private cellDeg = 0.25
  private hour = 0
  private kind: HeatLayer = 'risk'
  private frame = 0

  onAdd(map: L.Map) {
    const canvas = L.DomUtil.create('canvas', 'heat-canvas leaflet-zoom-hide')
    map.getPane('overlayPane')!.appendChild(canvas)
    this.canvas = canvas
    map.on('moveend zoomend resize', this.reset, this)
    this.reset()
    return this
  }

  onRemove(map: L.Map) {
    map.off('moveend zoomend resize', this.reset, this)
    cancelAnimationFrame(this.frame)
    this.canvas?.remove()
    this.canvas = null
    return this
  }

  /** `cellDeg` is the grid size the backend snapped the cells to. */
  setCells(cells: HeatCell[], cellDeg: number) {
    this.cells = cells
    this.cellDeg = cellDeg
    this.schedule()
  }

  setHour(hour: number) {
    if (hour === this.hour) return
    this.hour = hour
    this.schedule()
  }

  setKind(kind: HeatLayer) {
    if (kind === this.kind) return
    this.kind = kind
    this.schedule()
  }

  private reset() {
    if (!this.canvas || !this._map) return
    const size = this._map.getSize()
    const ratio = window.devicePixelRatio || 1
    this.canvas.width = size.x * ratio
    this.canvas.height = size.y * ratio
    this.canvas.style.width = `${size.x}px`
    this.canvas.style.height = `${size.y}px`
    L.DomUtil.setPosition(this.canvas, this._map.containerPointToLayerPoint([0, 0]))
    this.draw()
  }

  private schedule() {
    cancelAnimationFrame(this.frame)
    this.frame = requestAnimationFrame(() => this.draw())
  }

  private draw() {
    const canvas = this.canvas
    const map = this._map
    if (!canvas || !map) return
    const ctx = canvas.getContext('2d')!
    const ratio = window.devicePixelRatio || 1
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    if (!this.cells.length) return

    const size = map.getSize()
    const pad = 60
    let blur = 0

    for (const cell of this.cells) {
      const nw = map.latLngToContainerPoint([cell.lat + this.cellDeg / 2, cell.lon - this.cellDeg / 2])
      const se = map.latLngToContainerPoint([cell.lat - this.cellDeg / 2, cell.lon + this.cellDeg / 2])
      if (se.x < -pad || se.y < -pad || nw.x > size.x + pad || nw.y > size.y + pad) continue

      const value = cell[this.kind][this.hour] ?? 0
      const [r, g, b] = scaleColor(this.kind, value)
      ctx.fillStyle = `rgba(${r},${g},${b},${scaleAlpha(this.kind, value).toFixed(3)})`
      // +1 px overlap hides hairline gaps between neighbouring cells.
      ctx.fillRect(nw.x, nw.y, se.x - nw.x + 1, se.y - nw.y + 1)
      blur = se.x - nw.x
    }

    canvas.style.filter = `blur(${Math.min(Math.max(blur * 0.35, 2), 24).toFixed(1)}px)`
  }
}
