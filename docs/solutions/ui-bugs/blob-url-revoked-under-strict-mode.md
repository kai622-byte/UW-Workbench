---
title: A picture from a blob address shows as a broken image on the development server
date: 2026-12-09
category: ui-bugs
module: web
problem_type: ui_bug
component: frontend
symptoms:
  - A pasted or fetched picture shows as a broken image with only its alt text, on the development server only
  - The same screen works on a review link, which serves a production build
  - Unit tests and the review links' browser tests pass
root_cause: wrong_api
resolution_type: code_fix
severity: medium
tags: [react, strict-mode, object-url, use-effect, use-memo, vite-dev-server]
---

# A picture from a blob address shows as a broken image on the development server

## Problem

A component that makes a blob address with `URL.createObjectURL` inside `useMemo` and revokes it in an effect's clean-up shows a broken image on the development server.
The owner reviews work on a workspace stack, which is the development server, so the picture is missing exactly where the work is judged.

## Symptoms

- The `<img>` is in the page with the right label, and the picture never loads: the browser draws the alt text in an empty box.
- It happens on `make web` and on a Conductor workspace stack. It does not happen on a review link or its test twin, which serve a production build (`web/Dockerfile.static`).
- vitest passes, because jsdom has no `URL.createObjectURL` and the tests stub it. A browser test that only looks for an element with the image's label passes too, since a broken image still has its label.

## What Didn't Work

- Trusting the tests. The Suggest panel's unit tests and its browser test all passed with every thumbnail broken. The defect was found by looking at a screenshot taken from a real browser on the workspace stack.
- Copying the pattern already in the repository. `ImageView` in `web/src/components/review/AttachmentPreview.tsx` makes its address in `useMemo` and revokes it in a clean-up, and the Suggest panel's thumbnail was first written the same way. `ImageView` has the same defect on the development server and is unchanged as of this writing.

## Solution

Make the address in the same effect that revokes it, and set it on the image from there.
`Thumbnail` in `web/src/components/SuggestPanel.tsx` does this:

```tsx
function Thumbnail({ file, label }: { file: File; label: string }) {
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(file);
    if (image.current) image.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return <img ref={image} alt={label} />;
}
```

The address goes on the element through a ref because the repository's lint rules refuse a state update inside an effect.

The shape that breaks:

```tsx
const url = useMemo(() => URL.createObjectURL(file), [file]);
useEffect(() => () => URL.revokeObjectURL(url), [url]);
return <img src={url} alt={label} />;
```

The fix is on the branch that adds suggestions by email, unmerged as of this writing.

## Why This Works

The app renders inside `<StrictMode>` (`web/src/main.tsx`).
On the development server StrictMode mounts each component, runs every effect's clean-up once, and runs the effects again, to show effects that do not clean up after themselves.
With the address made in `useMemo`, that first clean-up revokes it, and `useMemo` does not run again, so the image is left pointing at a revoked address.
With the address made inside the effect, the second run of the effect makes a new one, so the mount, clean-up and mount again end with a live address.
A production build does not repeat effects, which is why a review link never shows the defect.

## Prevention

- Give a resource that must be released one owner: the effect that makes it is the effect that releases it. `useMemo` is for values, not for things with a lifetime.
- Prove that the picture loaded, not that its element exists. The browser test in `web/e2e/depth-machinery.spec.ts` waits for the thumbnail's `naturalWidth` to be above zero, and `web/src/components/SuggestPanel.test.tsx` renders the panel under StrictMode and checks that the address on the image was not revoked.
- Look at a screenshot from a real browser on the workspace stack before handing over a screen that draws a picture. This is the only check that found the defect.
- Recommended and not done here, because it changes product code: make `ImageView` in `web/src/components/review/AttachmentPreview.tsx` make its address inside its effect, or give both components one small hook that does. Until then two ways of making a blob address stand side by side, and the older one is the broken one.

## Related Issues

- None filed.
