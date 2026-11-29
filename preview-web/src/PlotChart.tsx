import { useI18n } from './i18n'
import Plotly from 'plotly.js-basic-dist-min'
import { useEffect, useRef, useState } from 'react'
import type { Data, Layout, PlotMouseEvent } from 'plotly.js'
import { categoryTicks, riderStyle, statisticText } from './data'
import { SourceNote } from './PageNotes'

export interface ChartSeries {
  id: string
  name: string
  x: (number | string)[]
  y: (number | string | null)[]
  text?: string[]
  type?: 'line' | 'scatter' | 'bar' | 'pie'
  orientation?: 'h' | 'v'
  base?: number[]
  colors?: string | string[]
  hovertemplate?: string
  showValues?: boolean
  markerSymbol?: 'circle' | 'square' | 'diamond' | 'triangle-up' | 'triangle-down' | 'cross' | 'x' | 'star'
}

export interface PlotChartProps {
  series: ChartSeries[]
  yTitle: string
  xTitle?: string
  height?: number
  baseline?: boolean
  theme: string
  timing?: boolean
  valueUnit?: string
  stacked?: boolean
  rank?: boolean
  showLegend?: boolean
  gpTicks?: boolean
  annotations?: { x: number; y: number; text: string; rider_id: string }[]
  onPoint?: (seriesIndex: number, pointIndex: number) => void
}

export default function PlotChart({ series, yTitle, xTitle, height = 340, baseline = false, theme, timing = false, valueUnit = 'points', stacked = false, rank = false, showLegend, gpTicks = false, annotations, onPoint }: PlotChartProps) {
  const { t, number, language } = useI18n()
  const units: Record<string, string> = {
    points: t('points'), rows: t('rows'), sessions: t('sessions'), records: t('records'),
    wins: t('Wins').toLowerCase(), podiums: t('GP podiums').toLowerCase(),
    appearances: t('GP appearances').toLowerCase(), rank: t('Championship rank').toLowerCase(),
  }
  const displayedUnit = units[valueUnit] ?? valueUnit
  const container = useRef<HTMLDivElement>(null)
  const [error, setError] = useState(false)
  const [compact, setCompact] = useState(false)
  const pointCallback = useRef(onPoint)
  useEffect(() => { pointCallback.current = onPoint }, [onPoint])
  useEffect(() => {
    const element = container.current
    return () => { if (element) Plotly.purge(element) }
  }, [])
  useEffect(() => {
    const element = container.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) setCompact(entry.contentRect.width < 560)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const element = container.current
    if (!element) return
    let active = true
    const style = getComputedStyle(document.documentElement)
    const color = (token: string) => style.getPropertyValue(token).trim()
    const data: Data[] = series.map((line): Data => {
      const rider = riderStyle(line.id)
      const markerColor = typeof line.colors === 'string' ? color(line.colors) : line.colors?.map(color) ?? color(rider.token)
      if (line.type === 'pie') return {
        type: 'pie', name: statisticText(line.name), labels: line.x, values: line.y, hole: 0.58,
        marker: { colors: line.colors == null ? undefined : typeof markerColor === 'string' ? line.x.map(() => markerColor) : markerColor }, sort: false,
        textinfo: 'percent', textposition: 'inside',
        hovertemplate: `%{label}<br>%{value:,.3~f} ${displayedUnit}<br>%{percent}<extra></extra>`,
      }
      if (line.type === 'bar') {
        const bar: Data & { base?: number[] } = {
          type: 'bar', name: statisticText(line.name), x: line.x, y: line.y,
          text: line.showValues ? (line.orientation === 'h' ? line.x : line.y).map((value) => value == null ? '' : typeof value === 'number' ? number(value) : value) : line.text,
          textposition: line.showValues ? 'outside' : 'none', cliponaxis: false,
          orientation: line.orientation ?? 'v', base: line.base,
          marker: { color: markerColor },
          hovertemplate: line.hovertemplate ? statisticText(line.hovertemplate) : (line.orientation === 'h'
            ? `%{y}<br>%{x:,.3~f} ${displayedUnit}<extra>%{fullData.name}</extra>`
            : `%{x}<br>%{y:,.3~f} ${displayedUnit}<extra>%{fullData.name}</extra>`),
        }
        return bar
      }
      return {
        type: 'scatter', mode: line.type === 'scatter' ? 'markers' : 'lines+markers', name: statisticText(line.name),
        x: line.x, y: line.y, text: line.text,
        line: { color: color(rider.token), width: 3, dash: rider.dash },
        marker: { size: line.type === 'scatter' ? 10 : 5, color: markerColor, symbol: line.markerSymbol ?? 'circle' }, connectgaps: false,
        ...(baseline ? { fill: 'tozeroy', fillcolor: color('--cp-accent-soft') } : {}),
        hovertemplate: line.hovertemplate ? statisticText(line.hovertemplate) : `%{x}<br>${timing ? '%{text}' : `%{y:,.3~f} ${displayedUnit}`}<extra>%{fullData.name}</extra>`,
      }
    })
    const ticks = categoryTicks(series, compact ? 4 : gpTicks ? Infinity : 8)
    const numericX = series.flatMap((line) => line.x.filter((value): value is number => typeof value === 'number'))
    const midpoint = (Math.min(...numericX) + Math.max(...numericX)) / 2
    const layout: Partial<Layout> = {
      height, autosize: true, margin: { t: 20, r: 16, b: series.length > 3 ? 140 : series.some((line) => line.type === 'pie') ? 110 : 76, l: 56 },
      paper_bgcolor: color('--cp-surface'), plot_bgcolor: color('--cp-surface'),
      font: { family: 'Segoe UI, Aptos, Calibri, sans-serif', color: color('--cp-text-muted'), size: 12 },
      xaxis: { title: xTitle ? { text: statisticText(xTitle), standoff: 12 } : undefined, showgrid: false, zeroline: false, nticks: compact ? 4 : 8, automargin: true, fixedrange: true,
        ...(ticks.length ? { tickmode: 'array', tickvals: ticks, ticktext: ticks.map((label) => compact && label.length > 22 ? `${label.slice(0, 20)}…` : label), tickangle: compact ? -25 : gpTicks ? -45 : 'auto' } : {}),
      },
      yaxis: {
        title: { text: statisticText(yTitle), standoff: 14 }, gridcolor: color('--cp-border'),
        zeroline: false, automargin: true, fixedrange: true, rangemode: timing || baseline || rank ? 'normal' : 'tozero',
        ...(rank ? { autorange: 'reversed', dtick: 1 } : {}),
        ...(series.some((line) => line.orientation === 'h') ? { autorange: 'reversed' } : {}),
      },
      hovermode: series.some((line) => line.type && line.type !== 'line') ? 'closest' : 'x unified',
      dragmode: false,
      hoverlabel: { bgcolor: color('--cp-surface'), bordercolor: color('--cp-border'), font: { color: color('--cp-text') } },
      showlegend: showLegend ?? (series.length > 1 || series.some((line) => line.type === 'pie')), legend: { orientation: 'h', y: -0.23 },
      barmode: stacked ? 'stack' : 'group',
      uirevision: `${theme}-${series.map((line) => line.id).join('-')}`,
      annotations: annotations?.map((annotation) => ({
        x: annotation.x, y: annotation.y, xref: 'x', yref: 'y',
        text: annotation.text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>'),
        showarrow: true, arrowhead: 2, ax: 0, ay: -48, xanchor: annotation.x > midpoint ? 'right' : 'left',
        bgcolor: color('--cp-surface'), bordercolor: color(riderStyle(annotation.rider_id).token), borderpad: 4,
        arrowcolor: color(riderStyle(annotation.rider_id).token),
        font: { color: color('--cp-text'), size: 10 },
      })),
      ...(baseline ? {
        shapes: [{
          type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0,
          line: { color: color('--cp-text-soft'), dash: 'dot', width: 1 },
        }],
      } : {}),
    }
    Plotly.react(element, data, layout, {
      responsive: true, displaylogo: false, displayModeBar: false, scrollZoom: false, doubleClick: false,
      locale: language,
      locales: { [language]: { dictionary: {}, format: { decimal: language === 'en' ? '.' : ',', thousands: language === 'en' ? ',' : '.', grouping: [3] } } },
    }).then((plot) => {
      if (!active) return
      setError(false)
      plot.removeAllListeners('plotly_click')
      plot.on('plotly_click', (event: PlotMouseEvent) => {
        const candidates = event.points.filter((point) => Number.isInteger(point.curveNumber) && Number.isInteger(point.pointNumber))
        let selected = candidates.length === 1 ? candidates[0] : undefined
        if (candidates.length > 1 && Number.isFinite(event.event?.clientX) && Number.isFinite(event.event?.clientY)) {
          // Unified hover reports several traces, not necessarily the clicked marker.
          let closest = Infinity
          for (const candidate of candidates) {
            const fullData: unknown = Reflect.get(candidate, 'fullData')
            if (!fullData || typeof fullData !== 'object' || !('uid' in fullData) || typeof fullData.uid !== 'string') continue
            const uid = fullData.uid
            const trace = Array.from(element.querySelectorAll('.scatterlayer .trace')).find((node) => node.classList.contains(`trace${uid}`))
            const marker = Array.from(trace?.querySelectorAll('.point') ?? []).find((node) => {
              const datum: unknown = Reflect.get(node, '__data__')
              return datum != null && typeof datum === 'object' && 'i' in datum && datum.i === candidate.pointNumber
            })
            if (!marker) continue
            const bounds = marker.getBoundingClientRect()
            if (!bounds.width || !bounds.height) continue
            const distance = Math.hypot(bounds.x + bounds.width / 2 - event.event.clientX,
              bounds.y + bounds.height / 2 - event.event.clientY)
            if (distance < closest) { closest = distance; selected = candidate }
          }
        }
        if (selected) {
          pointCallback.current?.(selected.curveNumber, selected.pointNumber)
        }
      })
    }).catch((failure: unknown) => {
      console.error('Chart rendering failed', failure)
      if (active) setError(true)
    })
    return () => {
      active = false
    }
  }, [series, yTitle, xTitle, height, baseline, theme, timing, displayedUnit, stacked, rank, showLegend, gpTicks, compact, annotations, language, number])
  return <>
    {error && <p role="alert">{t("This chart could not be rendered. The values remain available in the tables.")}</p>}
    <div ref={container} style={{ width: '100%', height }} />
    {compact && <SourceNote><p>{t("Axis labels are reduced on narrow charts; every point remains plotted. Full labels are available on hover or tap.")}</p></SourceNote>}
  </>
}
