
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  Activity,
  AlertCircle,
  CalendarDays,
  Check,
  Clock3,
  KeyRound,
  LockKeyhole,
  Mail,
  RefreshCw,
  Save,
  ShieldCheck,
  User,
  UserRound,
} from "lucide-react";

import { isAxiosError } from "axios";
import toast from "react-hot-toast";

import { useAuth } from "../context/AuthContext";
import { profileApi } from "../services/api";

import type {
  ProfileResponse,
  ProfileActivity,
} from "../types/auth";

/* ------------------------------------------------------------------ */
/* HELPERS                                                            */
/* ------------------------------------------------------------------ */

function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item: { msg?: string }) => item.msg ?? "")
        .filter(Boolean)
        .join(", ");
    }

    return (
      error.response?.data?.message ||
      error.message ||
      "An unexpected server error occurred."
    );
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "An unexpected error occurred.";
}

function formatDate(value?: string | null): string {
  if (!value) return "Not available";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

function formatDateTime(value?: string | null): string {
  if (!value) return "Not available";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getInitials(
  name?: string | null,
  email?: string | null,
): string {
  const value =
    name?.trim() ||
    email?.trim() ||
    "Research User";

  return (
    value
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join("") || "RU"
  );
}

function formatRole(role?: string | null): string {
  if (!role) return "Researcher";

  return role.charAt(0).toUpperCase() + role.slice(1);
}

function formatActivityAction(
  action?: string | null,
): string {
  if (!action) return "Activity";

  return action
    .replace(/[_-]/g, " ")
    .replace(/\b\w/g, (character) =>
      character.toUpperCase(),
    );
}

/* ------------------------------------------------------------------ */
/* PROFILE PAGE                                                       */
/* ------------------------------------------------------------------ */

export default function ProfilePage() {
  const { user, updateUser } = useAuth();

  const [profile, setProfile] =
    useState<ProfileResponse | null>(null);

  const [activities, setActivities] =
    useState<ProfileActivity[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isChangingPassword, setIsChangingPassword] =
    useState(false);

  const [profileError, setProfileError] = useState("");
  const [activityError, setActivityError] = useState("");

  const [fullName, setFullName] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showCurrentPassword, setShowCurrentPassword] =
    useState(false);

  const [showNewPassword, setShowNewPassword] =
    useState(false);

  /* -------------------------------------------------------------- */
  /* LOAD PROFILE                                                    */
  /* -------------------------------------------------------------- */

  const loadProfile = useCallback(async () => {
    setIsLoading(true);
    setProfileError("");

    try {
      const response = await profileApi.getMe();

      setProfile(response);
      setFullName(response.full_name ?? "");

      // Sinkronisasi data profil dengan AuthContext.
      updateUser(response);
    } catch (error) {
      const message = getErrorMessage(error);

      setProfileError(message);
      toast.error("Unable to load profile.");
    } finally {
      setIsLoading(false);
    }
  }, [updateUser]);

  /* -------------------------------------------------------------- */
  /* LOAD ACTIVITY                                                   */
  /* -------------------------------------------------------------- */

  const loadActivities = useCallback(async () => {
    setActivityError("");

    try {
      const response = await profileApi.getActivity();

      setActivities(response);
    } catch (error) {
      setActivities([]);
      setActivityError(getErrorMessage(error));
    }
  }, []);

  /* -------------------------------------------------------------- */
  /* INITIAL DATA                                                    */
  /* -------------------------------------------------------------- */

  useEffect(() => {
    void loadProfile();
    void loadActivities();
  }, [loadProfile, loadActivities]);

  /* -------------------------------------------------------------- */
  /* UPDATE PROFILE                                                  */
  /* -------------------------------------------------------------- */

  async function handleProfileSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    const normalizedName = fullName.trim();

    if (normalizedName.length < 2) {
      toast.error(
        "Full name must contain at least 2 characters.",
      );
      return;
    }

    if (normalizedName.length > 120) {
      toast.error(
        "Full name cannot exceed 120 characters.",
      );
      return;
    }

    setIsSaving(true);

    try {
      const updatedProfile =
        await profileApi.updateMe({
          full_name: normalizedName,
        });

      setProfile(updatedProfile);
      setFullName(updatedProfile.full_name);

      // Perbarui nama pada sidebar dan topbar secara langsung.
      updateUser(updatedProfile);

      toast.success("Profile updated successfully.");

      void loadActivities();
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setIsSaving(false);
    }
  }

  /* -------------------------------------------------------------- */
  /* CHANGE PASSWORD                                                 */
  /* -------------------------------------------------------------- */

  async function handlePasswordSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (
      !currentPassword ||
      !newPassword ||
      !confirmPassword
    ) {
      toast.error(
        "Please complete all password fields.",
      );
      return;
    }

    if (newPassword.length < 8) {
      toast.error(
        "New password must contain at least 8 characters.",
      );
      return;
    }

    if (newPassword !== confirmPassword) {
      toast.error(
        "New password confirmation does not match.",
      );
      return;
    }

    if (currentPassword === newPassword) {
      toast.error(
        "New password must be different.",
      );
      return;
    }

    setIsChangingPassword(true);

    try {
      await profileApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });

      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");

      setShowCurrentPassword(false);
      setShowNewPassword(false);

      toast.success(
        "Password changed successfully.",
      );

      void loadActivities();
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setIsChangingPassword(false);
    }
  }

  /* -------------------------------------------------------------- */
  /* PROFILE DATA                                                    */
  /* -------------------------------------------------------------- */

  const displayName =
    profile?.full_name ||
    user?.full_name ||
    "Research User";

  const displayEmail =
    profile?.email ||
    user?.email ||
    "Not available";

  const displayRole = formatRole(
    profile?.role || user?.role,
  );

  const initials = getInitials(
    displayName,
    displayEmail,
  );

  const accountStatus =
    profile?.is_active ??
    user?.is_active ??
    false;

  const createdAt = profile?.created_at;

  /* -------------------------------------------------------------- */
  /* LOADING STATE                                                   */
  /* -------------------------------------------------------------- */

  if (isLoading && !profile) {
    return (
      <div className="profile-page">
        <div className="profile-loading">
          <RefreshCw
            size={25}
            className="refresh-spinning"
          />

          <strong>Loading profile...</strong>

          <span>
            Retrieving your account information.
          </span>
        </div>
      </div>
    );
  }

  /* -------------------------------------------------------------- */
  /* ERROR STATE                                                     */
  /* -------------------------------------------------------------- */

  if (profileError && !profile) {
    return (
      <div className="profile-page">
        <div className="profile-error">
          <AlertCircle size={30} />

          <h2>Unable to load profile</h2>

          <p>{profileError}</p>

          <button
            type="button"
            className="primary-button"
            onClick={() => {
              void loadProfile();
              void loadActivities();
            }}
          >
            <RefreshCw size={16} />
            Try again
          </button>
        </div>
      </div>
    );
  }

  /* -------------------------------------------------------------- */
  /* RENDER                                                           */
  /* -------------------------------------------------------------- */

  return (
    <div className="profile-page">
      {/* PAGE HEADER */}

      <div className="profile-page-heading">
        <div>
          <div className="eyebrow">
            ACCOUNT / PROFILE
          </div>

          <h1>My Profile</h1>

          <p>
            Manage your personal information and account security.
          </p>
        </div>

        <button
          type="button"
          className="secondary-button"
          onClick={() => {
            void loadProfile();
            void loadActivities();
          }}
          disabled={isLoading}
        >
          <RefreshCw
            size={16}
            className={
              isLoading ? "refresh-spinning" : ""
            }
          />
          Refresh
        </button>
      </div>

      {/* PROFILE HERO */}

      <section className="profile-hero">
        <div className="profile-avatar">
          {initials}
        </div>

        <div className="profile-hero-info">
          <h2>{displayName}</h2>

          <span className="profile-email">
            <Mail size={15} />
            {displayEmail}
          </span>

          <div className="profile-hero-meta">
            <span className="profile-role">
              <ShieldCheck size={14} />
              {displayRole}
            </span>

            <span
              className={`profile-account-status ${
                accountStatus
                  ? "is-active"
                  : "is-inactive"
              }`}
            >
              <i />
              {accountStatus
                ? "Active account"
                : "Inactive account"}
            </span>
          </div>
        </div>
      </section>

      {/* MAIN CONTENT */}

      <div className="profile-content-grid">
        <div className="profile-main-column">
          {/* PERSONAL INFORMATION */}

          <section className="panel profile-card">
            <div className="profile-card-heading">
              <div className="profile-card-icon">
                <UserRound size={19} />
              </div>

              <div>
                <h2>Personal information</h2>

                <p>
                  Update the personal information associated
                  with your account.
                </p>
              </div>
            </div>

            <form onSubmit={handleProfileSubmit}>
              <div className="profile-form-grid">
                <label className="profile-field">
                  <span>Full name</span>

                  <input
                    type="text"
                    value={fullName}
                    onChange={(event) =>
                      setFullName(event.target.value)
                    }
                    placeholder="Enter your full name"
                    maxLength={120}
                    autoComplete="name"
                    required
                  />
                </label>

                <label className="profile-field">
                  <span>Email address</span>

                  <div className="profile-readonly-field">
                    <Mail size={16} />

                    <input
                      type="email"
                      value={displayEmail}
                      readOnly
                      disabled
                    />
                  </div>

                  <small>
                    Email address cannot be changed here.
                  </small>
                </label>

                <label className="profile-field">
                  <span>Account role</span>

                  <div className="profile-readonly-field">
                    <ShieldCheck size={16} />

                    <input
                      type="text"
                      value={displayRole}
                      readOnly
                      disabled
                    />
                  </div>

                  <small>
                    Contact an administrator to change your role.
                  </small>
                </label>
              </div>

              <div className="profile-form-actions">
                <button
                  type="submit"
                  className="primary-button"
                  disabled={isSaving}
                >
                  {isSaving ? (
                    <RefreshCw
                      size={16}
                      className="refresh-spinning"
                    />
                  ) : (
                    <Save size={16} />
                  )}

                  {isSaving
                    ? "Saving..."
                    : "Save changes"}
                </button>
              </div>
            </form>
          </section>

          {/* CHANGE PASSWORD */}

          <section className="panel profile-card">
            <div className="profile-card-heading">
              <div className="profile-card-icon">
                <KeyRound size={19} />
              </div>

              <div>
                <h2>Change password</h2>

                <p>
                  Update your password to keep your account secure.
                </p>
              </div>
            </div>

            <form onSubmit={handlePasswordSubmit}>
              <div className="profile-password-fields">
                <label className="profile-field">
                  <span>Current password</span>

                  <div className="profile-password-input">
                    <LockKeyhole size={16} />

                    <input
                      type={
                        showCurrentPassword
                          ? "text"
                          : "password"
                      }
                      value={currentPassword}
                      onChange={(event) =>
                        setCurrentPassword(event.target.value)
                      }
                      placeholder="Enter current password"
                      autoComplete="current-password"
                      required
                    />

                    <button
                      type="button"
                      onClick={() =>
                        setShowCurrentPassword(
                          (value) => !value,
                        )
                      }
                    >
                      {showCurrentPassword
                        ? "Hide"
                        : "Show"}
                    </button>
                  </div>
                </label>

                <label className="profile-field">
                  <span>New password</span>

                  <div className="profile-password-input">
                    <LockKeyhole size={16} />

                    <input
                      type={
                        showNewPassword
                          ? "text"
                          : "password"
                      }
                      value={newPassword}
                      onChange={(event) =>
                        setNewPassword(event.target.value)
                      }
                      placeholder="Enter new password"
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />

                    <button
                      type="button"
                      onClick={() =>
                        setShowNewPassword(
                          (value) => !value,
                        )
                      }
                    >
                      {showNewPassword
                        ? "Hide"
                        : "Show"}
                    </button>
                  </div>
                </label>

                <label className="profile-field">
                  <span>Confirm new password</span>

                  <div className="profile-password-input">
                    <LockKeyhole size={16} />

                    <input
                      type="password"
                      value={confirmPassword}
                      onChange={(event) =>
                        setConfirmPassword(event.target.value)
                      }
                      placeholder="Confirm new password"
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                  </div>
                </label>
              </div>

              <div className="profile-security-note">
                <ShieldCheck size={17} />

                <span>
                  Use a strong password with at least 8 characters.
                  Avoid reusing passwords from other accounts.
                </span>
              </div>

              <div className="profile-form-actions">
                <button
                  type="submit"
                  className="primary-button"
                  disabled={isChangingPassword}
                >
                  {isChangingPassword ? (
                    <RefreshCw
                      size={16}
                      className="refresh-spinning"
                    />
                  ) : (
                    <KeyRound size={16} />
                  )}

                  {isChangingPassword
                    ? "Updating password..."
                    : "Update password"}
                </button>
              </div>
            </form>
          </section>

          {/* RECENT ACTIVITY */}

          <section className="panel profile-card">
            <div className="profile-card-heading profile-activity-heading">
              <div className="profile-card-icon">
                <Activity size={19} />
              </div>

              <div>
                <h2>Recent activity</h2>

                <p>
                  Recent actions performed by your account.
                </p>
              </div>

              <button
                type="button"
                className="icon-button"
                aria-label="Refresh activity"
                title="Refresh activity"
                onClick={() => void loadActivities()}
              >
                <RefreshCw size={16} />
              </button>
            </div>

            {activityError ? (
              <div className="profile-inline-error">
                <AlertCircle size={17} />
                <span>{activityError}</span>
              </div>
            ) : activities.length > 0 ? (
              <div className="profile-activity-list">
                {activities.map((activity) => (
                  <ActivityItem
                    key={activity.id}
                    activity={activity}
                  />
                ))}
              </div>
            ) : (
              <div className="profile-empty-activity">
                <Activity size={27} />

                <strong>No recent activity</strong>

                <span>
                  Your account activity will appear here.
                </span>
              </div>
            )}
          </section>
        </div>

        {/* SIDEBAR */}

        <aside className="profile-side-column">
          {/* ACCOUNT OVERVIEW */}

          <section className="panel profile-card">
            <div className="profile-card-heading">
              <div className="profile-card-icon">
                <User size={19} />
              </div>

              <div>
                <h2>Account overview</h2>

                <p>Your account details.</p>
              </div>
            </div>

            <div className="profile-overview-list">
              <div className="profile-overview-item">
                <span>
                  <UserRound size={15} />
                  Account name
                </span>

                <strong>{displayName}</strong>
              </div>

              <div className="profile-overview-item">
                <span>
                  <Mail size={15} />
                  Email
                </span>

                <strong>{displayEmail}</strong>
              </div>

              <div className="profile-overview-item">
                <span>
                  <ShieldCheck size={15} />
                  Role
                </span>

                <strong>{displayRole}</strong>
              </div>

              <div className="profile-overview-item">
                <span>
                  <CalendarDays size={15} />
                  Member since
                </span>

                <strong>{formatDate(createdAt)}</strong>
              </div>

              <div className="profile-overview-item">
                <span>
                  <Clock3 size={15} />
                  Account status
                </span>

                <strong
                  className={
                    accountStatus
                      ? "profile-text-success"
                      : "profile-text-danger"
                  }
                >
                  {accountStatus ? "Active" : "Inactive"}
                </strong>
              </div>
            </div>
          </section>

          {/* SECURITY INFORMATION */}

          <section className="panel profile-card profile-security-card">
            <div className="profile-security-icon">
              <ShieldCheck size={25} />
            </div>

            <h3>Account security</h3>

            <p>
              Keep your account credentials private and
              use a strong password.
            </p>

            <div className="profile-security-status">
              <Check size={15} />
              Authentication enabled
            </div>
          </section>

          {/* ACCOUNT ID */}

          <section className="panel profile-card profile-id-card">
            <span>USER IDENTIFIER</span>

            <strong>
              {profile?.id ||
                user?.id ||
                "Not available"}
            </strong>
          </section>
        </aside>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* ACTIVITY ITEM                                                      */
/* ------------------------------------------------------------------ */

function ActivityItem({
  activity,
}: {
  activity: ProfileActivity;
}) {
  return (
    <div className="profile-activity-item">
      <div className="profile-activity-icon">
        <Activity size={16} />
      </div>

      <div className="profile-activity-content">
        <strong>
          {activity.description ||
            formatActivityAction(activity.action)}
        </strong>

        <span>
          {formatActivityAction(activity.action)}
          {activity.entity_type
            ? ` · ${activity.entity_type.replace(/[_-]/g, " ")}`
            : ""}
        </span>
      </div>

      <time>
        {formatDateTime(activity.created_at)}
      </time>
    </div>
  );
}
