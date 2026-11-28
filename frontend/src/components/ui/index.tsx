'use client';

import { AlertCircle, FileImage, X } from 'lucide-react';
import Link from 'next/link';
import Image from 'next/image';
import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';

export function Button({ variant = 'secondary', className = '', type = 'button', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button type={type} className={`control ${className}`} data-variant={variant} {...props} />;
}

export function IconButton({ label, children, ...props }: Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'aria-label'> & { label: string; children: ReactNode; variant?: Variant }) {
  return <Button title={label} aria-label={label} {...props} className={`control--icon ${props.className ?? ''}`}>{children}</Button>;
}

export function ActionLink({ href, children, variant = 'secondary' }: { href: string; children: ReactNode; variant?: Variant }) {
  return <Link href={href} data-variant={variant} className="control">{children}</Link>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

export function Callout({ children, tone = 'info' }: { children: ReactNode; tone?: 'error' | 'warning' | 'info' }) {
  return <div className="callout" data-tone={tone} role={tone === 'error' ? 'alert' : 'status'}><AlertCircle size={16} /><div>{children}</div></div>;
}

export function Empty({ title, detail, children }: { title: string; detail: string; children?: ReactNode }) {
  return <div className="empty-state"><h3>{title}</h3><p>{detail}</p>{children}</div>;
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div role="status" className="stacked"><span className="meta">{label}</span><div className="skeleton" aria-hidden="true" /><div className="skeleton" aria-hidden="true" /></div>;
}

export function Heading({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <header className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children && <div className="inline-actions">{children}</div>}</header>;
}

export function Dialog({ title, open, onClose, children, wide, drawer }: { title: string; open: boolean; onClose: () => void; children: ReactNode; wide?: boolean; drawer?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const element = dialog.current;
    if (open && element && !element.open) {
      element.showModal();
      element.querySelector<HTMLElement>('[data-initial-focus]')?.focus();
    }
    if (!open && element?.open) element.close();
  }, [open]);
  return <dialog ref={dialog} className={`dialog ${wide ? 'dialog--wide' : ''} ${drawer ? 'dialog--drawer' : ''}`} aria-labelledby={id}
    onCancel={(event) => { event.preventDefault(); onClose(); }} onClick={(event) => { if (event.target === dialog.current) onClose(); }}>
    <div className="dialog-head"><h2 id={id}>{title}</h2><IconButton label="Close dialog" variant="ghost" onClick={onClose}><X /></IconButton></div>
    <div className="dialog-body">{open && children}</div>
  </dialog>;
}

export function Preview({ src, alt, fit = 'cover', priority = false }: { src?: string; alt: string; fit?: 'cover' | 'contain'; priority?: boolean }) {
  const [status, setStatus] = useState<{ source: string; value: 'loaded' | 'failed' }>();
  const value = status?.source === src ? status?.value : undefined;
  return <div className="preview relative" data-fit={fit} data-pending={src && !value ? '' : undefined}>
    {src && value !== 'failed' ? <Image unoptimized fill priority={priority} src={src} alt={alt}
      sizes="(max-width: 650px) 100vw, (max-width: 1080px) 50vw, 33vw"
      onLoad={() => setStatus({ source: src, value: 'loaded' })}
      onError={() => setStatus({ source: src, value: 'failed' })} /> :
      <span className="inline-actions text-xs"><FileImage size={17} aria-hidden="true" /> {src ? 'Preview unavailable' : 'No design yet'}</span>}
  </div>;
}

export function State({ value }: { value: string }) {
  const normalized = value.toLowerCase();
  return <span className="state-label" data-state={normalized}>{normalized.charAt(0).toUpperCase() + normalized.slice(1)}</span>;
}
