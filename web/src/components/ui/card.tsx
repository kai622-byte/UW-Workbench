import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A card or section: the panel on the ground, a 1px border, 8px radius, no shadow. */
function Card({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      className={cn("rounded-lg border bg-card text-card-foreground", className)}
      {...props}
    />
  );
}

/**
 * The header row: the section header on the left, meta on the right, baseline aligned,
 * 14px 16px. No rule under it; a table that follows brings its own header fill.
 */
function CardHeader({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn("flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 px-4 py-3.5", className)}
      {...props}
    />
  );
}

function CardTitle({ className, ...props }: ComponentProps<"h2">) {
  return <h2 className={cn("type-section-header", className)} {...props} />;
}

/** The body: 16px sides; under a header row it starts right below it (the row has 14px). */
function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("p-4 not-first:pt-0", className)} {...props} />;
}

/**
 * A section as a card: the header row (title left, meta right), then the body with 16px
 * sides. A table inside goes full width under the header through `CardBleed`.
 */
function SectionCard({
  title,
  meta,
  id,
  level = 2,
  className,
  bodyClassName,
  children,
}: {
  title: ReactNode;
  meta?: ReactNode;
  id?: string;
  /** The heading level, 2 by default; 3 for a section inside a topic that has its own. */
  level?: 2 | 3;
  className?: string;
  bodyClassName?: string;
  children: ReactNode;
}) {
  const Heading = level === 3 ? "h3" : "h2";
  return (
    <Card id={id} className={cn("scroll-mt-20 overflow-hidden", className)}>
      <CardHeader>
        <Heading className="type-section-header">{title}</Heading>
        {meta && <div className="type-meta">{meta}</div>}
      </CardHeader>
      <div className={cn("space-y-3 px-4 pb-4", bodyClassName)}>{children}</div>
    </Card>
  );
}

/** A table that runs the card's full width, under its header row. */
function CardBleed({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("-mx-4 overflow-x-auto", className)} {...props} />;
}

export { Card, CardBleed, CardContent, CardHeader, CardTitle, SectionCard };
