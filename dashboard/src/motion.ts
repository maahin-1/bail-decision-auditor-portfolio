import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { RefObject } from "react";

gsap.registerPlugin(useGSAP);

/** Fade and slide in the children marked data-reveal, once per view. Skipped entirely under reduced motion. */
export function useReveal(scope: RefObject<HTMLElement | null>, key: string) {
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from("[data-reveal]", { opacity: 0, y: 12, duration: 0.35, ease: "power1.out", stagger: 0.05, clearProps: "all" });
      });
    },
    { scope, dependencies: [key], revertOnUpdate: true },
  );
}
