import Image from "next/image";
import Link from "next/link";

import { LoginForm } from "@/components/auth/LoginForm";

export default function LoginPage() {
  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="login-title">
        <div className="auth-brand">
          <Image className="auth-brand-logo" src="/maiexis-favicon.jpeg" alt="" width={40} height={40} />
          <span>Maiexis AI</span>
        </div>
        <h1 id="login-title">Welcome back</h1>
        <p className="muted">Sign in to continue learning.</p>
        <LoginForm />
        <p className="auth-switch">
          New here? <Link href="/register">Create an account</Link>
        </p>
      </section>
    </main>
  );
}
