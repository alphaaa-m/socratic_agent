"use client";

import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { useCurrentUser } from "@/hooks/useUsers";
import { changeMyPassword, deleteMyAccount, updateMyName } from "@/services/users";

export default function SettingsPage() {
  const router = useRouter();
  const client = useQueryClient();
  const { data: user, isLoading, error } = useCurrentUser();
  const [name, setName] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [deleteValue, setDeleteValue] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true); setNotice(null); setFormError(null);
    try {
      const updated = await updateMyName(name.trim());
      client.setQueryData(["users", "me"], updated);
      setName(""); setNotice("Your name was updated.");
    } catch (requestError) {
      setFormError(requestError instanceof Error ? requestError.message : "Could not update your name.");
    } finally { setBusy(false); }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setNotice(null); setFormError(null);
    try {
      await changeMyPassword(currentPassword, newPassword);
      setCurrentPassword(""); setNewPassword(""); setNotice("Your password was changed.");
    } catch (requestError) {
      setFormError(requestError instanceof Error ? requestError.message : "Could not change your password.");
    } finally { setBusy(false); }
  }

  async function deleteAccount() {
    setBusy(true); setFormError(null);
    try {
      await deleteMyAccount();
      client.clear();
      router.replace("/login");
      router.refresh();
    } catch (requestError) {
      setFormError(requestError instanceof Error ? requestError.message : "Could not delete your account.");
      setConfirmDelete(false);
    } finally { setBusy(false); }
  }

  if (isLoading) return <section className="page-section"><p className="muted">Loading account settings…</p></section>;
  if (error || !user) return <section className="page-section"><h1>Settings unavailable</h1><p className="form-error" role="alert">{error?.message ?? "Could not load your account."}</p></section>;

  return (
    <section className="page-section">
      <header className="page-hero">
        <p className="eyebrow">Account</p>
        <h1>Settings</h1>
        <p className="muted">Update your account details or remove your account and learning data.</p>
      </header>
      {notice && <p className="success-message" role="status">{notice}</p>}
      {formError && <p className="form-error" role="alert">{formError}</p>}
      <form className="admin-form" onSubmit={saveName}>
        <h2>Name</h2>
        <p className="muted">Current name: {user.name}</p>
        <label htmlFor="account-name">New name</label>
        <input id="account-name" value={name} onChange={(event) => setName(event.target.value)} minLength={1} maxLength={120} required />
        <button className="primary-button card-action" type="submit" disabled={busy || !name.trim()}>Save name</button>
      </form>
      <form className="admin-form" onSubmit={savePassword}>
        <h2>Password</h2>
        <label htmlFor="current-password">Current password</label>
        <input id="current-password" type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required />
        <label htmlFor="new-password">New password</label>
        <input id="new-password" type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={8} required />
        <button className="primary-button card-action" type="submit" disabled={busy || !currentPassword || !newPassword}>Change password</button>
      </form>
      <section className="danger-zone">
        <h2>Delete account</h2>
        <p>This permanently deletes your account and personal learning data.</p>
        <button className="danger-button" type="button" onClick={() => { setDeleteValue(""); setConfirmDelete(true); }}>Delete account</button>
      </section>
      {confirmDelete && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="delete-account-title" aria-describedby="delete-account-description">
            <h2 id="delete-account-title">Delete your account?</h2>
            <p id="delete-account-description">This action cannot be undone. Your account, sessions, messages, assessments, and progress will be deleted.</p>
            <label htmlFor="delete-confirmation">Type DELETE to confirm</label>
            <input id="delete-confirmation" value={deleteValue} onChange={(event) => setDeleteValue(event.target.value)} autoComplete="off" />
            <div className="dialog-actions">
              <button className="secondary-button" type="button" onClick={() => setConfirmDelete(false)} disabled={busy}>Cancel</button>
              <button className="danger-button" type="button" onClick={deleteAccount} disabled={busy || deleteValue !== "DELETE"}>{busy ? "Deleting…" : "Permanently delete account"}</button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
