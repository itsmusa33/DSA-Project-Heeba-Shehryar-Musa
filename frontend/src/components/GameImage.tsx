import { useEffect, useMemo, useRef, useState } from 'react';
import { cn, steamImageCandidates } from '../utils/format';

interface GameImageProps {
  src: string;
  name: string;
  hoverZoom?: boolean;
  className?: string;
}

/**
 * Hotlinks the Steam CDN header image locked to Steam's 460:215 cover ratio.
 * Cross-fades smoothly from a subtle placeholder surface into the loaded image.
 */
export function GameImage({ src, name, hoverZoom = false, className }: GameImageProps) {
  const candidates = useMemo(() => steamImageCandidates(src), [src]);
  const [idx, setIdx] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);

  useEffect(() => {
    setIdx(0);
    setLoaded(false);
  }, [src]);

  const currentSrc = candidates[idx];
  const isLoading = Boolean(currentSrc) && !loaded;

  useEffect(() => {
    const img = imgRef.current;
    if (img && img.complete && img.naturalWidth > 0) {
      setLoaded(true);
    }
  }, [currentSrc]);

  return (
    <div
      className={cn(
        'relative w-full aspect-[460/215] overflow-hidden rounded-md border border-hairline bg-surface',
        className,
      )}
    >
      {/* Subtle placeholder that cross-fades out once the image is ready */}
      <div
        className={cn(
          'flex h-full w-full items-center justify-center p-4 text-center transition-opacity duration-500 ease-out',
          isLoading && 'animate-pulse',
          loaded ? 'opacity-0' : 'opacity-100',
        )}
        aria-hidden={loaded}
      >
        <span className="line-clamp-2 text-xs font-medium text-ink-faint">{name}</span>
      </div>

      {currentSrc && (
        <img
          ref={imgRef}
          src={currentSrc}
          alt={`${name} cover`}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onLoad={() => setLoaded(true)}
          onError={() => {
            setLoaded(false);
            setIdx((i) => i + 1);
          }}
          className={cn(
            'absolute inset-0 block h-full w-full object-cover transition-[opacity,transform] duration-500 ease-out will-change-[opacity,transform]',
            loaded ? 'opacity-100 scale-100' : 'opacity-0 scale-[1.02]',
            hoverZoom && loaded && 'group-hover:scale-[1.03]',
          )}
        />
      )}
    </div>
  );
}
