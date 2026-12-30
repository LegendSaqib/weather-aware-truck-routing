/** The background maps a driver can choose from. None of them needs a key. */
const OPEN_FREE_MAP = 'https://tiles.openfreemap.org/styles'
const SATELLITE_TILES =
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'

/** Photos under the place names and borders of a street map, recoloured to stay readable. */
export function overSatellite(style) {
  const overlays = style.layers
    .filter(({ id, type }) => type === 'symbol' || id.startsWith('boundary'))
    .map((layer) => ({
      ...layer,
      paint:
        layer.type === 'symbol'
          ? { ...layer.paint, 'text-color': '#ffffff', 'text-halo-color': '#10242b', 'text-halo-width': 1.4 }
          : { ...layer.paint, 'line-color': '#ffffff', 'line-opacity': 0.6 },
    }))
  return {
    ...style,
    sources: {
      ...style.sources,
      satellite: {
        type: 'raster',
        tiles: [SATELLITE_TILES],
        tileSize: 256,
        maxzoom: 18,
        attribution: 'Imagery © Esri, Maxar, Earthstar Geographics',
      },
    },
    layers: [{ id: 'satellite', type: 'raster', source: 'satellite' }, ...overlays],
  }
}

export const MAP_VIEWS = [
  { id: 'light', label: 'Light', url: `${OPEN_FREE_MAP}/positron` },
  { id: 'streets', label: 'Streets', url: `${OPEN_FREE_MAP}/liberty` },
  { id: 'satellite', label: 'Satellite', url: `${OPEN_FREE_MAP}/positron`, isDark: true, transform: overSatellite },
  { id: 'dark', label: 'Dark', url: `${OPEN_FREE_MAP}/dark`, isDark: true },
]
