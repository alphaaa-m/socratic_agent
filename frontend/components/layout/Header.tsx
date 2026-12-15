import Image from "next/image";
import Link from "next/link";

import { UserMenu } from "@/components/layout/UserMenu";

export function Header() {
  return (
    <header className="app-header">
      <Link className="brand" href="/dashboard" aria-label="Maiexis AI dashboard">
        <Image className="brand-logo" src="/maiexis-favicon.jpeg" alt="" width={40} height={40} />
        <span className="brand-copy">Maiexis AI</span>
      </Link>
      <UserMenu />
    </header>
  );
}
