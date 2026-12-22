import Image from "next/image";
import Link from "next/link";

import { LoginForm } from "@/components/auth/LoginForm";

export default function LoginPage() {
  return (
    <main className="auth-page">
      <aside className="auth-story"><span>Ask. Think. Discover.</span><p>It starts with <em>a question.</em></p></aside>
      <section className="auth-card" aria-labelledby="login-title">
        <Link href="/" className="auth-brand">
          <Image className="auth-brand-logo" src="/maiexis-favicon.jpeg" alt="" width={40} height={40} />
          <span>Maiexis AI</span>
        </Link>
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
