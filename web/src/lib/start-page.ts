import type { Me } from "@/lib/api";

export function startPages(user: Me) {
  return [
    { path: "/queue", label: "Work queue", permission: "submission:read" },
    { path: "/brief", label: "Brief" },
    { path: "/portfolio/overview", label: "Portfolio", permission: "portfolio:read" },
  ].filter((page) => !page.permission || user.permissions.includes(page.permission));
}

function key(user: Me) {
  return `uw.start.${user.organisation.id}.${user.id}`;
}

/** Recheck permissions on each sign-in, including after a change of role. */
export function startPage(user: Me) {
  const pages = startPages(user);
  try {
    const stored = localStorage.getItem(key(user));
    return pages.find((page) => page.path === stored)?.path ?? pages[0]!.path;
  } catch {
    return pages[0]!.path;
  }
}

export function saveStartPage(user: Me, path: string) {
  if (!startPages(user).some((page) => page.path === path)) return false;
  try {
    localStorage.setItem(key(user), path);
    return true;
  } catch {
    return false;
  }
}
