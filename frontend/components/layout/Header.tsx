import Link from "next/link";

import { UserMenu } from "@/components/layout/UserMenu";

export function Header() {
  return (
    <header className="app-header">
      <Link className="brand" href="/dashboard" aria-label="Socratic Agent dashboard">
        <span className="brand-mark" aria-hidden="true">S</span>
        <span className="brand-copy">Socratic Agent</span>
      </Link>
      <UserMenu />
    </header>
  );
}
