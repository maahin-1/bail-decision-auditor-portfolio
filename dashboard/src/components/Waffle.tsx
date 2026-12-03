/** Ten-by-ten picture of a share out of 100. Filled circle = yes, empty ring = no, so colour is never the only signal.
 *  It is decorative for assistive technology: the sentence beside it states the same number, so it is hidden from them. */
export function Waffle({ filled }: { filled: number }) {
  const count = Math.max(0, Math.min(100, Math.round(filled)));
  return (
    <svg role="img" aria-hidden="true" viewBox="0 0 200 200" className="h-auto w-full max-w-[260px]">
      {Array.from({ length: 100 }, (_, i) => {
        const cx = (i % 10) * 20 + 10;
        const cy = Math.floor(i / 10) * 20 + 10;
        return i < count ? (
          <circle key={i} className="waffle-on" cx={cx} cy={cy} r={8} fill="var(--color-ok)" />
        ) : (
          <circle key={i} className="waffle-off" cx={cx} cy={cy} r={7} fill="none" stroke="var(--color-muted-ink)" strokeWidth={2} />
        );
      })}
    </svg>
  );
}
