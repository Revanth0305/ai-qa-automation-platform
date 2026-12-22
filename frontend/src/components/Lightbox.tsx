import { X } from 'lucide-react';

interface LightboxProps {
  src: string | null;
  caption?: string;
  onClose: () => void;
}

export function Lightbox({ src, caption, onClose }: LightboxProps) {
  if (!src) return null;
  return (
    <div className="lightbox-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label="Screenshot preview">
      <div
        onClick={(e) => e.stopPropagation()}
        style={{ position: 'relative', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}
      >
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={onClose}
          style={{ position: 'absolute', top: -42, right: 0 }}
        >
          <X size={14} /> Close
        </button>
        <img src={src} alt={caption || 'Playwright failure screenshot'} className="lightbox-img" />
        {caption && (
          <div style={{ fontSize: 13, color: '#cbd5e1', background: '#0b1222', padding: '6px 12px', borderRadius: 8 }}>
            {caption}
          </div>
        )}
      </div>
    </div>
  );
}
