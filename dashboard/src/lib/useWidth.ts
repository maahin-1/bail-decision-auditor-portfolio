import { useEffect, useState, type RefObject } from "react";

/** Width of an element, tracked with ResizeObserver; `fallback` is used before the first measurement (and in tests). */
export function useWidth(ref: RefObject<HTMLElement | null>, fallback = 640): number {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const update = () => setWidth(Math.max(280, Math.round(el.getBoundingClientRect().width)) || fallback);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref, fallback]);
  return width;
}
