"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { useCurrentUser } from "@/hooks/useUsers";

import { LayoutGrid, LibraryBig, History, ChartNoAxesCombined, Settings2, Users, Files, BookOpen, ArrowUpRight, Menu, X } from "lucide-react";

const icons = { "/dashboard": LayoutGrid, "/subjects": LibraryBig, "/sessions": History, "/progress": ChartNoAxesCombined, "/settings": Settings2, "/admin/users": Users, "/admin/documents": Files, "/admin/subjects": BookOpen };

const studentLinks = [
  ["Dashboard", "/dashboard"],
  ["Subjects", "/subjects"],
  ["Session history", "/sessions"],
  ["Progress", "/progress"],
  ["Settings", "/settings"],
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const current = studentLinks.find(([,path]) => pathname === path || pathname.startsWith(path + "/"));
  const { data: user } = useCurrentUser();
  const link = (label: string, href: keyof typeof icons) => {
    const Icon = icons[href];
    const isActive = pathname === href || pathname.startsWith(`${href}/`);

    return (
      <Link
        key={href}
        className={isActive ? "active" : ""}
        href={href}
        onClick={() => setOpen(false)}
        aria-current={isActive ? "page" : undefined}
      >
        <Icon size={19} aria-hidden />{label}
      </Link>
    );
  };

  return (
    <aside className="sidebar" aria-label="Main navigation" data-open={open}>
      <button className="nav-toggle" aria-expanded={open} aria-controls="workspace-nav" onClick={() => setOpen(!open)}>
        {open ? <X size={19} aria-hidden /> : <Menu size={19} aria-hidden />} {open ? "Close menu" : "Menu"}
        <span>{current?.[0] ?? "Administration"}</span>
      </button>
      <nav id="workspace-nav">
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
      <Link href="/" className="home-return">Maiexis home <ArrowUpRight size={16} aria-hidden /></Link>
    </aside>
  );
}
