"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useCurrentUser } from "@/hooks/useUsers";

const studentLinks = [
  ["Dashboard", "/dashboard"],
  ["Subjects", "/subjects"],
  ["Session history", "/sessions"],
  ["Progress", "/progress"],
  ["Settings", "/settings"],
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const { data: user } = useCurrentUser();
  const link = (label: string, href: string) => {
    const isActive = pathname === href || pathname.startsWith(`${href}/`);

    return (
      <Link
        key={href}
        className={isActive ? "active" : ""}
        href={href}
        aria-current={isActive ? "page" : undefined}
      >
        {label}
      </Link>
    );
  };

  return (
    <aside className="sidebar" aria-label="Main navigation">
      <nav>
        <p className="nav-label">Learn</p>
        {studentLinks.map(([label, href]) => link(label, href))}
        {user?.role === "admin" && (
          <>
            <p className="nav-label">Admin</p>
            {link("Subjects", "/admin/subjects")}
            {link("Users", "/admin/users")}
            {link("Documents", "/admin/documents")}
          </>
        )}
      </nav>
    </aside>
  );
}
