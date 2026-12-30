"use client";

import { useGuardedNavigation } from "./unsaved-changes";
import type { ComponentPropsWithoutRef } from "react";

type Props = Omit<ComponentPropsWithoutRef<"a">, "href"> & { href: string };

// Next synchronizes usePathname with native history without a server navigation.
export function StudentLink({ href, onClick, ...props }: Props) {
  const leave = useGuardedNavigation();
  return (
    <a {...props} href={href} onClick={(event) => {
      onClick?.(event);
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey ||
          event.shiftKey || event.altKey || props.target || props.download) return;
      event.preventDefault();
      if (location.pathname + location.search + location.hash === href) return window.scrollTo(0, 0);
      leave(() => {
        window.history.pushState(null, "", href);
        window.scrollTo(0, 0);
      });
    }} />
  );
}
