import Link from "next/link";

import { RegisterForm } from "@/components/auth/RegisterForm";

export default function RegisterPage() {
  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="register-title">
        <div className="auth-brand">
          <span className="brand-mark" aria-hidden="true">S</span>
          <span>Socratic Agent</span>
        </div>
        <h1 id="register-title">Create your account</h1>
        <p className="muted">Your learning profile will be ready when you sign in.</p>
        <RegisterForm />
        <p className="auth-switch">
          Already have an account? <Link href="/login">Sign in</Link>
        </p>
      </section>
    </main>
  );
}
