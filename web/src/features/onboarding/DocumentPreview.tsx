import { useCallback } from 'react'

/** Local preview: the image never leaves the browser to be shown. */
export function DocumentPreview({ file }: { file: File }) {
  // The ref creates the URL and its cleanup releases it, so an unused photo is not kept in memory.
  const showFile = useCallback(
    (image: HTMLImageElement) => {
      const url = URL.createObjectURL(file)
      image.src = url
      return () => {
        URL.revokeObjectURL(url)
      }
    },
    [file],
  )
  return (
    <img
      ref={showFile}
      alt="Vista previa del documento"
      className="h-38 w-60 max-w-full shrink-0 rounded-lg border border-slate-200 bg-brand-soft object-contain"
    />
  )
}
