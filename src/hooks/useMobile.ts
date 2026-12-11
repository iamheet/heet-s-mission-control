import { useState, useEffect } from "react";

/**
 * Returns true when the viewport width is below `breakpoint` px.
 * Reactive — updates on window resize via MediaQueryList.
 */
export function useIsMobile(breakpoint = 768): boolean {
  // Must start false on both server and client's first render — reading
  // window.innerWidth in the initializer makes the client's first render
  // disagree with the SSR markup it's hydrating against (React discards
  // the whole tree and re-renders from scratch: hydration error #418).
  // The real value is set in the effect below, right after mount.
  const [isMobile, setIsMobile] = useState<boolean>(false);

  useEffect(() => {
    const mql = window.matchMedia(`(max-width: ${breakpoint - 1}px)`);
    setIsMobile(mql.matches);
    const handler = (e: MediaQueryListEvent) => setIsMobile(e.matches);
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, [breakpoint]);

  return isMobile;
}

/**
 * Returns true if the user has requested reduced motion at the OS level.
 */
export function usePrefersReducedMotion(): boolean {
  // Same hydration-safety reasoning as useIsMobile above.
  const [reduced, setReduced] = useState<boolean>(false);

  useEffect(() => {
    const mql = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(mql.matches);
    const handler = (e: MediaQueryListEvent) => setReduced(e.matches);
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, []);

  return reduced;
}
