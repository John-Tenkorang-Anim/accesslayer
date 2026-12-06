import Link from "next/link";

/**
 * The accessLayer mark: layers of information drawn as one stack, the top
 * one solid. Decorative; the wordmark next to it carries the name.
 */
export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
      className="brand-mark"
    >
      <path d="M16 19.5 3.5 13.2 6.6 11.7 16 16.4l9.4-4.7 3.1 1.5z" fill="var(--brand-3, #d1d1d6)" />
      <path d="M16 24.6 3.5 18.3 6.6 16.8 16 21.5l9.4-4.7 3.1 1.5z" fill="var(--brand-2, #aeaeb2)" />
      <path d="M16 14.4 3.5 8.1 16 1.8l12.5 6.3z" fill="var(--brand-1, #5856d6)" />
      <path d="M16 29.7 3.5 23.4 6.6 21.9 16 26.6l9.4-4.7 3.1 1.5z" fill="var(--brand-0, #636366)" />
    </svg>
  );
}

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="brand">
      <BrandMark />
      <span className="brand-word">
        access<span>Layer</span>
      </span>
    </Link>
  );
}
