import type { LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";

type Look = "plain" | "primary" | "danger" | "quiet";

const CLASS: Record<Look, string> = {
  plain: "button",
  primary: "button button-primary",
  danger: "button button-danger",
  quiet: "button button-quiet",
};

interface Common {
  look?: Look;
  icon?: LucideIcon;
  children: ReactNode;
  className?: string;
}

type ButtonProps = Common & Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className" | "children">;

export function Button({
  look = "plain",
  icon: Icon,
  children,
  className = "",
  ...rest
}: ButtonProps) {
  return (
    <button type="button" className={`${CLASS[look]} ${className}`} {...rest}>
      {Icon && <Icon aria-hidden />}
      {children}
    </button>
  );
}

export function ButtonLink({
  look = "plain",
  icon: Icon,
  children,
  className = "",
  to,
}: Common & { to: string }) {
  return (
    <Link to={to} className={`${CLASS[look]} ${className}`}>
      {Icon && <Icon aria-hidden />}
      {children}
    </Link>
  );
}

/** A link that leaves the interface: a file to download or the preview of an application. */
export function ButtonAnchor({
  look = "plain",
  icon: Icon,
  children,
  className = "",
  href,
  newTab = false,
}: Common & { href: string; newTab?: boolean }) {
  return (
    <a
      href={href}
      className={`${CLASS[look]} ${className}`}
      {...(newTab ? { target: "_blank", rel: "noreferrer" } : { download: true })}
    >
      {Icon && <Icon aria-hidden />}
      {children}
    </a>
  );
}
