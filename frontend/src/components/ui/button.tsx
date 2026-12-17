import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

/**
 * Buttons: orange primary for the one main action per area, white secondary for everything else.
 * The same classes style links that look like buttons (`buttonVariants`), so a link never
 * pretends to be a button and vice versa.
 */
const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-md border text-[13px] font-medium whitespace-nowrap transition-colors duration-150 outline-none select-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none disabled:cursor-not-allowed data-disabled:pointer-events-none [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        primary:
          "border-transparent bg-button-primary text-button-primary-text hover:bg-button-primary-hover active:bg-button-primary-pressed disabled:bg-disabled disabled:text-disabled-foreground data-disabled:bg-disabled data-disabled:text-disabled-foreground",
        secondary:
          "border-button-secondary-border bg-button-secondary text-button-secondary-text hover:bg-button-secondary-hover active:bg-disabled disabled:text-disabled-foreground aria-expanded:bg-button-secondary-hover",
        ghost:
          "border-transparent bg-transparent text-secondary-foreground hover:bg-button-secondary-hover hover:text-foreground active:bg-disabled disabled:text-disabled-foreground aria-expanded:bg-button-secondary-hover",
        danger:
          "border-transparent bg-error text-button-primary-text hover:bg-error-foreground active:bg-error-foreground disabled:bg-disabled disabled:text-disabled-foreground",
        link: "h-auto border-transparent px-0 text-button-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-[38px] px-3.5",
        sm: "h-8 px-2.5 text-xs",
        icon: "size-[38px]",
        "icon-sm": "size-8",
      },
    },
    defaultVariants: { variant: "secondary", size: "default" },
  },
);

/**
 * `loading` disables the button (no duplicate submissions), marks it aria-busy and shows a spinner.
 * With `loadingText` ("Saving…") the label swaps while the request is in flight. Both labels are
 * laid out in the same grid cell, so the button keeps the width of the longer one and nothing
 * around it moves. Callers clear `loading` when the request settles, success or failure.
 */
function Button({
  className,
  variant,
  size,
  loading,
  loadingText,
  children,
  disabled,
  ...props
}: ButtonPrimitive.Props &
  VariantProps<typeof buttonVariants> & { loading?: boolean; loadingText?: string }) {
  const spinner = <Loader2 className="motion-safe:animate-spin" aria-hidden="true" />;
  let content: React.ReactNode;
  if (loadingText) {
    content = (
      <span className="inline-grid">
        <span
          aria-hidden={loading || undefined}
          className={cn("col-start-1 row-start-1 inline-flex items-center justify-center gap-1.5", loading && "invisible")}
        >
          {children}
        </span>
        <span
          aria-hidden={!loading || undefined}
          className={cn("col-start-1 row-start-1 inline-flex items-center justify-center gap-1.5", !loading && "invisible")}
        >
          {spinner}
          {loadingText}
        </span>
      </span>
    );
  } else {
    content = (
      <>
        {loading && spinner}
        {children}
      </>
    );
  }
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size }), className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {content}
    </ButtonPrimitive>
  );
}

export { Button, buttonVariants };
