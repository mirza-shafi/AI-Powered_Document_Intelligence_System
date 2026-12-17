"use client";

import { Menu as MenuPrimitive } from "@base-ui/react/menu";
import { Tooltip as TooltipPrimitive } from "@base-ui/react/tooltip";
import { MoreHorizontal, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/*
 * Dropdowns and tooltips are Base UI primitives (already a dependency), which give us
 * outside-click and Escape dismissal, arrow-key navigation, typeahead, focus return to the
 * trigger, collision-aware positioning and a portal. Only styling lives here.
 */

export const popupClass =
  "origin-[var(--transform-origin)] rounded-lg border bg-popover text-popover-foreground shadow-popover outline-none transition-[opacity,scale] duration-150 ease-out data-ending-style:scale-[0.97] data-ending-style:opacity-0 data-starting-style:scale-[0.97] data-starting-style:opacity-0";

const itemClass =
  "flex w-full cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-[13px] text-secondary-foreground outline-none select-none data-highlighted:bg-button-secondary-hover data-highlighted:text-foreground data-disabled:cursor-not-allowed data-disabled:text-disabled-foreground [&_svg]:size-4 [&_svg]:shrink-0";

export const Menu = {
  Root: MenuPrimitive.Root,
  Trigger: MenuPrimitive.Trigger,
  Popup({
    children,
    align = "end",
    className,
    label,
  }: {
    children: React.ReactNode;
    align?: "start" | "center" | "end";
    className?: string;
    label?: string;
  }) {
    return (
      <MenuPrimitive.Portal>
        <MenuPrimitive.Positioner sideOffset={6} align={align} className="z-50 outline-none">
          <MenuPrimitive.Popup aria-label={label} className={cn(popupClass, "min-w-48 p-1", className)}>
            {children}
          </MenuPrimitive.Popup>
        </MenuPrimitive.Positioner>
      </MenuPrimitive.Portal>
    );
  },
  Item({
    icon: Icon,
    children,
    onClick,
    disabled,
    danger,
    closeOnClick = true,
  }: {
    icon?: LucideIcon;
    children: React.ReactNode;
    onClick: () => void;
    disabled?: boolean;
    danger?: boolean;
    closeOnClick?: boolean;
  }) {
    return (
      <MenuPrimitive.Item
        onClick={onClick}
        disabled={disabled}
        closeOnClick={closeOnClick}
        className={cn(itemClass, danger && "text-error-foreground data-highlighted:text-error-foreground")}
      >
        {Icon && <Icon aria-hidden="true" />}
        {children}
      </MenuPrimitive.Item>
    );
  },
  /** In-app navigation through Next's Link so client routing (and the shell) is kept. */
  LinkItem({
    icon: Icon,
    href,
    children,
    external,
  }: {
    icon?: LucideIcon;
    href: string;
    children: React.ReactNode;
    external?: boolean;
  }) {
    return (
      <MenuPrimitive.LinkItem
        closeOnClick
        className={itemClass}
        render={
          external ? <a href={href} target="_blank" rel="noopener noreferrer" /> : <Link href={href} />
        }
      >
        {Icon && <Icon aria-hidden="true" />}
        {children}
      </MenuPrimitive.LinkItem>
    );
  },
  Separator() {
    return <MenuPrimitive.Separator className="-mx-1 my-1 h-px bg-border" />;
  },
  Label({ children }: { children: React.ReactNode }) {
    return <div className="px-2.5 pt-1.5 pb-1 text-[11px] font-semibold text-muted-foreground">{children}</div>;
  },
};

/** The "..." button that opens a row's action menu. */
export function RowActions({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={label} className={cn(buttonVariants({ variant: "ghost", size: "icon-sm" }))}>
        <MoreHorizontal aria-hidden="true" />
      </Menu.Trigger>
      <Menu.Popup label={label}>{children}</Menu.Popup>
    </Menu.Root>
  );
}

export const TooltipProvider = TooltipPrimitive.Provider;

/** Icon-only button: the accessible name comes from `label`, and sighted mouse users get it as a tooltip. */
export function IconButton({
  label,
  children,
  className,
  variant = "ghost",
  size = "icon",
  side = "bottom",
  ...props
}: Omit<React.ComponentProps<typeof Button>, "aria-label"> & {
  label: string;
  side?: "top" | "bottom" | "left" | "right";
}) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger
        render={<Button variant={variant} size={size} aria-label={label} className={className} {...props} />}
      >
        {children}
      </TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Positioner sideOffset={6} side={side} className="z-50">
          <TooltipPrimitive.Popup className="rounded-md bg-brand-primary px-2 py-1 text-xs font-medium text-button-primary-text transition-opacity duration-150 data-ending-style:opacity-0 data-starting-style:opacity-0">
            {label}
          </TooltipPrimitive.Popup>
        </TooltipPrimitive.Positioner>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
