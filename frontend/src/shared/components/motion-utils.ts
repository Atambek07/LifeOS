import { useEffect, useRef, useState } from 'react';

export const EASE = [0.2, 0.7, 0.2, 1] as const;

export const staggerParent = {
  hidden: {},
  show: { transition: { staggerChildren: 0.04 } },
};

export const riseChild = {
  hidden: { opacity: 0, y: 6 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: EASE } },
};

/**
 * Counts how many times `condition` turned from false to true while mounted (0 on first render).
 * `undefined` means "not loaded yet": data arriving already true is not a celebration.
 * Use the count as a React key to replay a one-shot animation.
 */
export function useCelebration(condition: boolean | undefined): number {
  const [count, setCount] = useState(0);
  const was = useRef(condition);
  useEffect(() => {
    if (condition && was.current === false) setCount((n) => n + 1);
    was.current = condition;
  }, [condition]);
  return count;
}
