import { useCallback, useState } from "react";

/** The width of an element in pixels, and 0 until it is known. */
export function useWidth(): [(element: HTMLElement | null) => void, number] {
  const [width, setWidth] = useState(0);

  const measure = useCallback((element: HTMLElement | null) => {
    if (element === null) {
      return;
    }

    const observer = new ResizeObserver(([entry]) => {
      setWidth(Math.floor(entry?.contentRect.width ?? 0));
    });
    observer.observe(element);

    return () => {
      observer.disconnect();
    };
  }, []);

  return [measure, width];
}
