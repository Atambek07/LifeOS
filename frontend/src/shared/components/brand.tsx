import styles from './brand.module.css';

/**
 * LifeOS mark: an orbit with a moving "day" dot around a core — the
 * Plan → Execute → Track → Reflect → Improve loop as a single glyph.
 */
export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <span className={styles.mark} style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 40 40" width={size} height={size}>
        <rect width="40" height="40" rx="12" fill="#5650e6" />
        <circle
          cx="20"
          cy="20"
          r="11"
          fill="none"
          stroke="rgb(255 255 255 / 45%)"
          strokeWidth="2"
        />
        <path
          d="M20 9 A11 11 0 0 1 31 20"
          fill="none"
          stroke="#fff"
          strokeWidth="2.6"
          strokeLinecap="round"
        />
        <circle cx="20" cy="20" r="3.6" fill="#fff" />
        <circle cx="31" cy="20" r="2.8" fill="#fff" />
      </svg>
    </span>
  );
}
