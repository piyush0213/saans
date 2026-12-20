import { useEffect } from 'react'
import { useMap } from 'react-leaflet'
import { mapStyle } from '../api.js'

// Amazon Location Service vector map under the Leaflet dots, with India's official borders. Loaded on demand.
export default function BaseMap() {
  const map = useMap()
  useEffect(() => {
    if (!mapStyle) return
    let layer, gone = false
    Promise.all([import('@maplibre/maplibre-gl-leaflet'), import('maplibre-gl/dist/maplibre-gl.css')]).then(([m]) => {
      if (gone) return
      layer = (m.maplibreGL || m.default.maplibreGL || m.default)({ style: mapStyle, attributionControl: false })
      layer.addTo(map)
      map.attributionControl.addAttribution('© AWS, HERE')
    })
    return () => { gone = true; if (layer) map.removeLayer(layer) }
  }, [map])
  return null
}
