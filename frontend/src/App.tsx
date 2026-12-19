import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import type {
  FormEvent,
  ReactNode,
} from "react";

import {
  Activity,
  ArrowRight,
  Bell,
  Brain,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  ClipboardList,
  CloudUpload,
  FileImage,
  FileText,
  FlaskConical,
  Gauge,
  Grid2X2,
  History,
  Home,
  Layers3,
  LogOut,
  Menu,
  MoreHorizontal,
  Pencil,
  Plus,
  RefreshCw,
  Scan,
  Search,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Upload,
  Users,
  X,
  Zap,
} from "lucide-react";

import type { LucideIcon } from "lucide-react";

import {
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";

import ProtectedRoute from "./routes/ProtectedRoute";

const BackendLoginPage = lazy(() => import("./pages/LoginPage"));
const BackendRegisterPage = lazy(() => import("./pages/RegisterPage"));
const ActualNotFoundPage = lazy(() => import("./pages/NotFoundPage"));
const SegmentationWorkspacePage = lazy(() => import("./pages/SegmentationPage"));
const ModelComparisonPage = lazy(() => import("./pages/ModelComparisonPage"));
const SegmentationHistoryPage = lazy(() => import("./pages/SegmentationHistoryPage"));
const QualityControlPage = lazy(() => import("./pages/QualityControlPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));
const ReportPage = lazy(() => import("./pages/ReportPage"));
const AdminManagementPage = lazy(() => import("./pages/AdminManagementPage"));
const AuditTrailPage = lazy(() => import("./pages/AuditTrailPage"));
const SystemMonitoringPage = lazy(() => import("./pages/SystemMonitoringPage"));
const ModelRegistryPage = lazy(() => import("./pages/ModelRegistryPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const MRI2DPreprocessingPage = lazy(() => import("./pages/MRI2DPreprocessingPage"));
// STAGE 26: EXPERIMENT TRACKING
const ExperimentManagementPage = lazy(() => import("./pages/ExperimentManagementPage"));
import { useAuth } from "./context/AuthContext";

import {
  createPatient,
  getPatients,
} from "./services/segmentationApi";

import {
  getMRIPreview,
  uploadMRI,
  type MRIUploadResponse,
} from "./services/mriApi";

import type {
  PatientSummary,
} from "./types/segmentation";

import "./App.css";
import "./medical-theme.css";
const RefinementPage = lazy(() => import("./pages/RefinementPage"));
/* ------------------------------------------------------------------ */
/* TYPES                                                              */
/* ------------------------------------------------------------------ */

type NavItem = {
  label: string;
  path: string;
  icon: LucideIcon;
  section: string;
};

type BackendStatus = "checking" | "online" | "offline";

/* ------------------------------------------------------------------ */
/* NAVIGATION                                                         */
/* ------------------------------------------------------------------ */

const navigation: NavItem[] = [
  {
    label: "Overview",
    path: "/dashboard",
    icon: Home,
    section: "WORKSPACE",
  },
  {
    label: "Patient Management",
    path: "/patients",
    icon: Users,
    section: "WORKSPACE",
  },
  {
    label: "MRI Upload",
    path: "/upload",
    icon: CloudUpload,
    section: "WORKSPACE",
  },
  {
    label: "Preprocessing",
    path: "/preprocessing",
    icon: SlidersHorizontal,
    section: "WORKSPACE",
  },
  {
    label: "Segmentation Workspace",
    path: "/segmentation",
    icon: Scan,
    section: "AI ANALYSIS",
  },
  {
    label: "Refinement Tools",
    path: "/refinement",
    icon: Pencil,
    section: "AI ANALYSIS",
  },
  {
    label: "Polygon Editor",
    path: "/polygon",
    icon: Layers3,
    section: "AI ANALYSIS",
  },
  {
    label: "Model Comparison",
    path: "/comparison",
    icon: ArrowRight,
    section: "AI ANALYSIS",
  },
  {
    label: "Segmentation History",
    path: "/history",
    icon: History,
    section: "RESEARCH",
  },
  {
    label: "Quality Control",
    path: "/quality",
    icon: ShieldCheck,
    section: "RESEARCH",
  },
  {
    label: "Analytics & Reports",
    path: "/analytics",
    icon: Gauge,
    section: "RESEARCH",
  },
  {
    label: "Reports & Export",
    path: "/reports",
    icon: FileText,
    section: "RESEARCH",
  },
  {
    label: "Experiment Tracking",
    path: "/experiments",
    icon: FlaskConical,
    section: "RESEARCH",
  },
  {
    label: "Model Registry",
    path: "/models",
    icon: Brain,
    section: "SYSTEM",
  },
  {
    label: "User & Assignment Management",
    path: "/admin",
    icon: ShieldCheck,
    section: "SYSTEM",
  },
  {
    label: "Audit Trail",
    path: "/admin/audit-logs",
    icon: ClipboardList,
    section: "SYSTEM",
  },
  {
    label: "System Monitoring",
    path: "/admin/monitoring",
    icon: Activity,
    section: "SYSTEM",
  },
  {
    label: "Settings",
    path: "/settings",
    icon: Settings,
    section: "SYSTEM",
  },
  {
    label: "My Profile",
    path: "/profile",
    icon: Users,
    section: "SYSTEM",
  },
  {
    label: "Documentation",
    path: "/documentation",
    icon: CircleHelp,
    section: "SYSTEM",
  },
];

const ADMIN_PATHS = [
  "/admin",
  "/admin/audit-logs",
  "/admin/monitoring",
];

/* ------------------------------------------------------------------ */
/* ROOT APP                                                           */
/* ------------------------------------------------------------------ */

export default function App() {
  return (
    <Suspense
      fallback={
        <div
          className="flex min-h-[40vh] items-center justify-center px-6 text-sm text-slate-500"
          role="status"
          aria-live="polite"
        >
          Loading page...
        </div>
      }
    >
      <Routes>
      {/* PUBLIC ROUTES */}

      <Route
        path="/login"
        element={<BackendLoginPage />}
      />

      <Route
        path="/register"
        element={<BackendRegisterPage />}
      />

      {/* PROTECTED ROUTES */}

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route
            path="/"
            element={<Navigate to="/dashboard" replace />}
          />

          <Route
            path="/dashboard"
            element={<DashboardPage />}
          />

          <Route
            path="/patients"
            element={<PatientsPage />}
          />

          <Route
            path="/upload"
            element={<UploadPage />}
          />

          <Route
            path="/preprocessing"
            element={<MRI2DPreprocessingPage />}
          />

          <Route
            path="/segmentation"
            element={<SegmentationWorkspacePage />}
          />

          <Route
            path="/refinement"
            element={<RefinementPage />}
          />

          <Route
            path="/polygon"
            element={<RefinementPage mode="polygon" />}
          />

          <Route
            path="/comparison"
            element={<ModelComparisonPage />}
          />

          {/* STAGE 17: SEGMENTATION HISTORY */}

          <Route
            path="/history"
            element={<SegmentationHistoryPage />}
          />

          {/* STAGE 18: QUALITY CONTROL */}

          <Route
            path="/quality"
            element={<QualityControlPage />}
          />

          {/* STAGE 19: ANALYTICS */}

          <Route
            path="/analytics"
            element={<AnalyticsPage />}
          />

          {/* STAGE 19: REPORTING & EXPORT */}

          <Route
            path="/reports"
            element={<ReportPage />}
          />

          {/* STAGE 26: EXPERIMENT TRACKING */}

          <Route
            path="/experiments"
            element={<ExperimentManagementPage />}
          />

          {/* STAGE 20: USER & ASSIGNMENT MANAGEMENT */}

          <Route
            path="/admin"
            element={
              <AdminOnlyRoute>
                <AdminManagementPage />
              </AdminOnlyRoute>
            }
          />

          {/* STAGE 21: ADMIN AUDIT TRAIL */}

          <Route
            path="/admin/audit-logs"
            element={
              <AdminOnlyRoute>
                <AuditTrailPage />
              </AdminOnlyRoute>
            }
          />

          {/* STAGE 22: SYSTEM MONITORING */}

          <Route
            path="/admin/monitoring"
            element={
              <AdminOnlyRoute>
                <SystemMonitoringPage />
              </AdminOnlyRoute>
            }
          />

          {/* USER PROFILE */}

          <Route
            path="/profile"
            element={<ProfilePage />}
          />

          {/* SYSTEM */}

          <Route
            path="/models"
            element={<ModelRegistryPage />}
          />

          <Route
            path="/settings"
            element={<SettingsPage />}
          />

          <Route
            path="/documentation"
            element={<DocumentationPage />}
          />
        </Route>
      </Route>

      {/* NOT FOUND */}

      <Route
        path="*"
        element={<ActualNotFoundPage />}
      />
      </Routes>
    </Suspense>
  );
}

/* ------------------------------------------------------------------ */
/* ADMIN ROUTE PROTECTION                                             */
/* ------------------------------------------------------------------ */

function AdminOnlyRoute({
  children,
}: {
  children: ReactNode;
}) {
  const { user } = useAuth();

  if (user?.role !== "admin") {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}

/* ------------------------------------------------------------------ */
/* APP SHELL                                                          */
/* ------------------------------------------------------------------ */

function AppShell() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);

  const searchInputRef = useRef<HTMLInputElement>(null);

  const location = useLocation();
  const navigate = useNavigate();

  const { user, logout } = useAuth();

  const displayName =
    user?.full_name || user?.email || "Research User";

  const displayRole = user?.role
    ? user.role.charAt(0).toUpperCase() + user.role.slice(1)
    : "Researcher";

  const initials =
    displayName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join("") || "RU";

  const isAdmin = user?.role === "admin";

  /* AVAILABLE NAVIGATION */

  const availableNavigation = useMemo(() => {
    return navigation.filter(
      (item) => !ADMIN_PATHS.includes(item.path) || isAdmin,
    );
  }, [isAdmin]);

  /* WORKSPACE SEARCH */

  const filteredNavigation = useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();

    if (!normalizedQuery) {
      return availableNavigation.slice(0, 8);
    }

    return availableNavigation.filter((item) => {
      return (
        item.label.toLowerCase().includes(normalizedQuery) ||
        item.section.toLowerCase().includes(normalizedQuery) ||
        item.path.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [availableNavigation, searchQuery]);

  function handleSearchSelect(path: string) {
    navigate(path);

    setSearchQuery("");
    setSearchOpen(false);

    searchInputRef.current?.blur();
  }

  function handleSearchClear() {
    setSearchQuery("");
    searchInputRef.current?.focus();
  }

  /* KEYBOARD SHORTCUTS */

  useEffect(() => {
    function handleKeyboardShortcut(event: KeyboardEvent) {
      const isSearchShortcut =
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === "k";

      if (isSearchShortcut) {
        event.preventDefault();

        setSearchOpen(true);

        requestAnimationFrame(() => {
          searchInputRef.current?.focus();
        });
      }

      if (event.key === "Escape") {
        setSearchOpen(false);
        setSearchQuery("");

        searchInputRef.current?.blur();
      }
    }

    window.addEventListener("keydown", handleKeyboardShortcut);

    return () => {
      window.removeEventListener(
        "keydown",
        handleKeyboardShortcut,
      );
    };
  }, []);

  /* CLOSE SEARCH WHEN ROUTE CHANGES */

  useEffect(() => {
    setSearchOpen(false);
    setSearchQuery("");
    setMobileMenuOpen(false);
  }, [location.pathname]);

  /* LOGOUT */

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="app-shell">
      <Sidebar
        mobileMenuOpen={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
        onLogout={handleLogout}
        userName={displayName}
        userRole={displayRole}
        userInitials={initials}
        isAdmin={isAdmin}
      />

      {mobileMenuOpen && (
        <button
          className="mobile-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      <main className="main-area">
        <header className="topbar">
          <button
            className="icon-button mobile-menu-button"
            onClick={() => setMobileMenuOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={20} />
          </button>

          <div className="breadcrumb">
            <span>BrainTumor Segmentation</span>
            <ChevronRight size={15} />
            <strong>{getPageTitle(location.pathname)}</strong>
          </div>

          <div className="topbar-actions">
            {/* WORKSPACE SEARCH */}

            <div className="workspace-search top-search-wrapper">
              <div
                className={`top-search workspace-search-label ${
                  searchOpen ? "top-search-active" : ""
                }`}
              >
                <Search size={17} />

                <input
                  ref={searchInputRef}
                  type="search"
                  value={searchQuery}
                  placeholder="Search workspace..."
                  autoComplete="off"
                  onFocus={() => setSearchOpen(true)}
                  onChange={(event) => {
                    setSearchQuery(event.target.value);
                    setSearchOpen(true);
                  }}
                  aria-label="Search workspace navigation"
                  aria-expanded={searchOpen}
                  aria-controls="workspace-search-results"
                  role="combobox"
                  aria-autocomplete="list"
                />

                {searchQuery ? (
                  <button
                    type="button"
                    className="search-clear"
                    aria-label="Clear search"
                    onClick={handleSearchClear}
                  >
                    <X size={15} />
                  </button>
                ) : (
                  <kbd>Ctrl K</kbd>
                )}
              </div>

              {searchOpen && (
                <div
                  className="workspace-search-dropdown workspace-search-results top-search-results"
                  id="workspace-search-results"
                  role="listbox"
                >
                  <div className="search-dropdown-heading top-search-heading">
                    <span>
                      {searchQuery.trim()
                        ? "SEARCH RESULTS"
                        : "QUICK NAVIGATION"}
                    </span>

                    <span>
                      {filteredNavigation.length} results
                    </span>
                  </div>

                  {filteredNavigation.length > 0 ? (
                    <div className="search-result-list">
                      {filteredNavigation.map((item) => {
                        const Icon = item.icon;

                        return (
                          <button
                            key={item.path}
                            type="button"
                            className={`search-result workspace-search-result top-search-result ${
                              location.pathname === item.path
                                ? "search-result-active"
                                : ""
                            }`}
                            onClick={() =>
                              handleSearchSelect(item.path)
                            }
                            role="option"
                            aria-selected={
                              location.pathname === item.path
                            }
                          >
                            <span className="search-result-icon">
                              <Icon size={17} />
                            </span>

                            <span className="search-result-copy top-search-result-copy">
                              <strong>{item.label}</strong>

                              <small>
                                {item.section} · {item.path}
                              </small>
                            </span>

                            <ArrowRight size={15} />
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="search-no-results top-search-empty">
                      <Search size={22} />

                      <strong>No results found</strong>

                      <span>
                        Try another page name or keyword.
                      </span>
                    </div>
                  )}

                  <div className="search-dropdown-footer top-search-footer">
                    <span>
                      <kbd>Esc</kbd> to close
                    </span>

                    <span>
                      Search workspace pages
                    </span>
                  </div>
                </div>
              )}
            </div>

            <button
              className="icon-button notification-button"
              aria-label="Notifications"
              type="button"
            >
              <Bell size={19} />
              <span className="notification-dot" />
            </button>

            {/* USER PROFILE BUTTON */}

            <button
              className="top-user"
              type="button"
              onClick={() => navigate("/profile")}
              aria-label="Open my profile"
              title="My Profile"
            >
              <div className="avatar">{initials}</div>

              <div className="top-user-copy">
                <strong>{displayName}</strong>
                <span>{displayRole}</span>
              </div>

              <ChevronDown size={15} />
            </button>
          </div>
        </header>

        <div className="page-container">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* PAGE TITLE                                                         */
/* ------------------------------------------------------------------ */

function getPageTitle(path: string) {
  return (
    navigation.find((item) => item.path === path)?.label ??
    "Overview"
  );
}

/* ------------------------------------------------------------------ */
/* SIDEBAR                                                            */
/* ------------------------------------------------------------------ */

function Sidebar({
  mobileMenuOpen,
  onClose,
  onLogout,
  userName,
  userRole,
  userInitials,
  isAdmin,
}: {
  mobileMenuOpen: boolean;
  onClose: () => void;
  onLogout: () => void;
  userName: string;
  userRole: string;
  userInitials: string;
  isAdmin: boolean;
}) {
  const sections = [
    "WORKSPACE",
    "AI ANALYSIS",
    "RESEARCH",
    "SYSTEM",
  ];

  return (
    <aside
      className={`sidebar ${
        mobileMenuOpen ? "sidebar-open" : ""
      }`}
    >
      <div className="brand">
        <div className="brand-mark">
          <Brain size={23} />
        </div>

        <div>
          <strong>BrainTumor</strong>
          <span>SEGMENTATION</span>
        </div>

        <button
          className="icon-button sidebar-close"
          onClick={onClose}
          aria-label="Close menu"
          type="button"
        >
          <X size={19} />
        </button>
      </div>

      <div className="workspace-switcher">
        <div className="workspace-icon">
          <FlaskConical size={17} />
        </div>

        <div className="workspace-copy">
          <span>WORKSPACE</span>
          <strong>Research Lab</strong>
        </div>

        <ChevronDown size={15} />
      </div>

      <nav className="sidebar-nav">
        {sections.map((section) => {
          const sectionItems = navigation
            .filter((item) => item.section === section)
            .filter(
              (item) =>
                !ADMIN_PATHS.includes(item.path) || isAdmin,
            );

          if (sectionItems.length === 0) {
            return null;
          }

          return (
            <div className="nav-section" key={section}>
              <p>{section}</p>

              {sectionItems.map((item) => {
                const Icon = item.icon;

                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={
                      item.path === "/dashboard" ||
                      item.path === "/admin"
                    }
                    onClick={onClose}
                    className={({ isActive }) =>
                      `nav-link ${isActive ? "active" : ""}`
                    }
                  >
                    <Icon size={18} strokeWidth={1.8} />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          );
        })}
      </nav>

      <div className="sidebar-bottom">
        <div className="storage-card">
          <div className="storage-heading">
            <span>Research storage</span>
            <span className="storage-status">DEMO</span>
          </div>

          <div className="storage-track">
            <span />
          </div>

          <small>
            Storage connection not configured
          </small>
        </div>

        <button
          className="profile-button"
          onClick={onLogout}
          type="button"
        >
          <div className="avatar">{userInitials}</div>

          <div className="profile-copy">
            <strong>{userName}</strong>
            <span>{userRole}</span>
          </div>

          <LogOut size={17} />
        </button>
      </div>
    </aside>
  );
}

/* ------------------------------------------------------------------ */
/* SHARED PAGE COMPONENTS                                             */
/* ------------------------------------------------------------------ */

function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>

      {action && (
        <div className="heading-action">
          {action}
        </div>
      )}
    </div>
  );
}

function SectionCard({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="panel section-card">
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
      </div>

      {children}
    </section>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  note,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <div className="stat-icon">
          <Icon size={19} />
        </div>

        <span className="stat-label">{label}</span>
      </div>

      <strong className="stat-value">{value}</strong>
      <span className="stat-note">{note}</span>
    </div>
  );
}

function SystemRow({
  icon: Icon,
  name,
  status,
  good = false,
  statusClass = "",
}: {
  icon: LucideIcon;
  name: string;
  status: string;
  good?: boolean;
  statusClass?: string;
}) {
  return (
    <div className="system-row">
      <div className="system-icon">
        <Icon size={17} />
      </div>

      <span>{name}</span>

      <span
        className={`system-status ${
          good ? "system-good" : ""
        } ${statusClass}`}
      >
        <i />
        {status}
      </span>
    </div>
  );
}

function ModelCard({
  name,
  type,
  file,
  input,
  description,
}: {
  name: string;
  type: string;
  file: string;
  input: string;
  description: string;
}) {
  return (
    <div className="model-card">
      <div className="model-card-top">
        <div className="model-icon"><Brain size={22} /></div>
        <span className="status-pill status-neutral">CONFIGURED</span>
      </div>
      <h3>{name}</h3>
      <span className="model-type">{type}</span>
      <p>{description}</p>
      <div className="model-meta">
        <span>Format <strong>{file}</strong></span>
        <span>Input <strong>{input}</strong></span>
      </div>
    </div>
  );
}

function FormField({
  label,
  placeholder,
  disabled = false,
}: {
  label: string;
  placeholder: string;
  disabled?: boolean;
}) {
  return (
    <label className="form-field">
      <span>{label}</span>
      <input
        placeholder={placeholder}
        disabled={disabled}
      />
    </label>
  );
}

function EmptyTable({
  icon: Icon,
  title,
  description,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
}) {
  return (
    <div className="empty-state table-empty">
      <div className="empty-icon">
        <Icon size={26} />
      </div>

      <h3>{title}</h3>
      <p>{description}</p>
    </div>
  );
}


/* ------------------------------------------------------------------ */
/* DASHBOARD                                                          */
/* ------------------------------------------------------------------ */

function DashboardPage() {
  const [backendStatus, setBackendStatus] =
    useState<BackendStatus>("checking");

  const [lastBackendCheck, setLastBackendCheck] =
    useState<Date | null>(null);

  const [isRefreshingBackend, setIsRefreshingBackend] =
    useState(false);

  const checkBackendRef = useRef<() => void>(() => {});

  /* BACKEND HEALTH CHECK */

  useEffect(() => {
    let isMounted = true;

    let activeController: AbortController | null = null;

    let timeoutId: number | null = null;

    const apiBaseUrl =
      import.meta.env.VITE_API_BASE_URL ||
      "http://127.0.0.1:8000/api";

    const healthUrl =
      `${apiBaseUrl.replace(/\/+$/, "")}/health/health`;

    async function checkBackend(manual = false) {
      activeController?.abort();

      if (timeoutId !== null) {
        window.clearTimeout(timeoutId);
      }

      const controller = new AbortController();

      activeController = controller;

      if (manual && isMounted) {
        setIsRefreshingBackend(true);
        setBackendStatus("checking");
      }

      timeoutId = window.setTimeout(() => {
        controller.abort();
      }, 5000);

      try {
        const response = await fetch(healthUrl, {
          method: "GET",
          headers: {
            Accept: "application/json",
          },
          signal: controller.signal,
          cache: "no-store",
        });

        if (!response.ok) {
          throw new Error(
            `Backend health check failed: ${response.status}`,
          );
        }

        if (isMounted) {
          setBackendStatus("online");
          setLastBackendCheck(new Date());
        }
      } catch {
        if (isMounted) {
          setBackendStatus("offline");
          setLastBackendCheck(new Date());
        }
      } finally {
        if (timeoutId !== null) {
          window.clearTimeout(timeoutId);
          timeoutId = null;
        }

        if (isMounted) {
          setIsRefreshingBackend(false);
        }

        if (activeController === controller) {
          activeController = null;
        }
      }
    }

    void checkBackend();

    checkBackendRef.current = () => {
      void checkBackend(true);
    };

    const intervalId = window.setInterval(() => {
      void checkBackend();
    }, 30000);

    return () => {
      isMounted = false;

      window.clearInterval(intervalId);

      if (timeoutId !== null) {
        window.clearTimeout(timeoutId);
      }

      activeController?.abort();

      checkBackendRef.current = () => {};
    };
  }, []);

  /* BACKEND STATUS PRESENTATION */

  const backendLabel =
    backendStatus === "checking"
      ? "Checking"
      : backendStatus === "online"
        ? "Online"
        : "Offline";

  const backendIsOnline = backendStatus === "online";

  const backendNote =
    backendStatus === "checking"
      ? "Checking backend health endpoint"
      : backendStatus === "online"
        ? "FastAPI health endpoint responding"
        : "Unable to reach FastAPI health endpoint";

  const backendCheckTime = lastBackendCheck
    ? lastBackendCheck.toLocaleTimeString()
    : "Not checked yet";

  const backendStatusClass =
    backendStatus === "online"
      ? "system-good"
      : backendStatus === "offline"
        ? "system-error"
        : "system-checking";

  return (
    <>
      <PageHeading
        eyebrow="RESEARCH OVERVIEW"
        title="BrainTumor AI Dashboard"
        description="Monitor your MRI studies, segmentation workflows, and model activity."
        action={
          <NavLink
            to="/upload"
            className="primary-button"
          >
            <Plus size={17} />
            New MRI Study
          </NavLink>
        }
      />

      <div className="notice-banner">
        <div className="notice-icon">
          <FlaskConical size={19} />
        </div>

        <div>
          <strong>Research environment</strong>
          <p>
            Patient management is connected to the patient API.
            MRI upload and research reporting workflows may
            require their respective backend integrations.
            AI model inference is available through the
            Segmentation Workspace.
          </p>
        </div>

        <span className="notice-tag">DEVELOPMENT</span>
      </div>

      <div className="stats-grid">
        <StatCard
          icon={Users}
          label="Total patients"
          value="—"
          note="See Patient Management"
        />

        <StatCard
          icon={FileImage}
          label="MRI studies"
          value="—"
          note="MRI API integration pending"
        />

        <StatCard
          icon={Scan}
          label="Segmentation runs"
          value="—"
          note="Inference history integration pending"
        />

        <StatCard
          icon={Activity}
          label="AI models"
          value="2"
          note="Attention U-Net and YOLO11-Seg"
        />
      </div>

      <div className="dashboard-grid">
        <section className="panel activity-panel">
          <div className="panel-heading">
            <div>
              <h2>Research activity</h2>
              <p>Recent activity across your workspace</p>
            </div>

            <button
              className="subtle-button"
              aria-label="More activity options"
              type="button"
            >
              <MoreHorizontal size={19} />
            </button>
          </div>

          <div className="empty-state">
            <div className="empty-icon">
              <ClipboardList size={27} />
            </div>

            <h3>No activity yet</h3>

            <p>
              Your MRI uploads and segmentation runs
              will appear here after history integration.
            </p>

            <NavLink
              to="/segmentation"
              className="text-link"
            >
              Open segmentation workspace
              <ArrowRight size={15} />
            </NavLink>
          </div>
        </section>

        <section className="panel status-panel">
          <div className="panel-heading">
            <div>
              <h2>System status</h2>
              <p>
                Last backend check: {backendCheckTime}
              </p>
            </div>

            <span className="status-pill status-neutral">
              DEVELOPMENT
            </span>
          </div>

          <SystemRow
            icon={Activity}
            name="Frontend application"
            status="Running"
            good
          />

          <SystemRow
            icon={Zap}
            name="FastAPI backend"
            status={backendLabel}
            good={backendIsOnline}
            statusClass={backendStatusClass}
          />

          <SystemRow
            icon={Grid2X2}
            name="Neon PostgreSQL"
            status="Configured"
          />

          <SystemRow
            icon={Brain}
            name="AI model services"
            status="2 models"
            good
          />

          <div className="backend-health-note backend-status-detail">
            <span
              className={`backend-health-indicator ${
                backendIsOnline
                  ? "backend-health-online"
                  : backendStatus === "offline"
                    ? "backend-health-offline"
                    : "backend-health-checking"
              }`}
            />

            <span aria-live="polite">
              {backendNote}
            </span>

            <button
              type="button"
              className="backend-refresh-button"
              onClick={() => checkBackendRef.current()}
              disabled={isRefreshingBackend}
              aria-label="Check backend status again"
              title="Check backend status again"
            >
              <RefreshCw
                size={14}
                className={
                  isRefreshingBackend ? "refresh-spinning" : ""
                }
              />
            </button>
          </div>
        </section>
      </div>

      <section className="section-block">
        <div className="section-title-row">
          <div>
            <h2>AI model registry</h2>
            <p>Trained segmentation models</p>
          </div>

          <NavLink
            to="/models"
            className="text-link"
          >
            View registry
            <ArrowRight size={15} />
          </NavLink>
        </div>

        <div className="model-grid">
          <ModelCard
            name="Attention U-Net"
            type="TensorFlow / Keras"
            file=".keras"
            input="512 × 512 × 3"
            description="Attention-based encoder-decoder architecture for multi-class MRI segmentation."
          />

          <ModelCard
            name="YOLO11-Seg"
            type="PyTorch / Ultralytics"
            file=".pt"
            input="640 × 640"
            description="Instance segmentation model for object-level tumor region analysis."
          />
        </div>
      </section>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* PATIENT MANAGEMENT                                                 */
/* ------------------------------------------------------------------ */

function PatientsPage() {
  const { user } = useAuth();

  const canCreatePatient =
    user?.role === "admin" ||
    (user?.role === "researcher" || user?.role === "examiner");

  const [query, setQuery] = useState("");
  const [showForm, setShowForm] = useState(false);

  const [patients, setPatients] = useState<PatientSummary[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [subjectLabel, setSubjectLabel] = useState("");
  const [age, setAge] = useState("");
  const [notes, setNotes] = useState("");

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  /* LOAD PATIENTS */

  const loadPatients = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const data = await getPatients();

      setPatients(data);
    } catch (err) {
      console.error("Failed to load patients:", err);

      setError(
        "Failed to load patient records. Check your connection and account permissions.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPatients();
  }, [loadPatients]);

  /* RESET FORM */

  function resetForm() {
    setSubjectLabel("");
    setAge("");
    setNotes("");
  }

  /* CREATE PATIENT */

  async function handleCreatePatient(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (!canCreatePatient) {
      setError(
        "Your account does not have permission to create patient records.",
      );

      return;
    }

    const normalizedLabel = subjectLabel.trim();

    if (normalizedLabel.length < 2) {
      setError(
        "Research subject label must contain at least 2 characters.",
      );

      return;
    }

    const parsedAge =
      age.trim() === "" ? null : Number(age);

    if (
      parsedAge !== null &&
      (
        !Number.isInteger(parsedAge) ||
        parsedAge < 0 ||
        parsedAge > 120
      )
    ) {
      setError(
        "Age must be a whole number between 0 and 120.",
      );

      return;
    }

    if (notes.trim().length > 5000) {
      setError(
        "Study notes must not exceed 5000 characters.",
      );

      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      await createPatient({
        subject_label: normalizedLabel,
        age: parsedAge,
        notes: notes.trim() || null,
      });

      resetForm();
      setShowForm(false);

      setSuccess(
        "Patient record created successfully.",
      );

      await loadPatients();
    } catch (err) {
      console.error("Failed to create patient:", err);

      setError(
        "Failed to create patient. Check your account permissions and input data.",
      );
    } finally {
      setSaving(false);
    }
  }

  /* FILTER PATIENTS */

  const filteredPatients = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();

    if (!normalizedQuery) {
      return patients;
    }

    return patients.filter((patient) => {
      const searchText = [
        patient.patient_code,
        patient.subject_label,
        patient.full_name,
        patient.name,
      ]
        .filter(
          (value): value is string =>
            typeof value === "string" && value.length > 0,
        )
        .join(" ")
        .toLowerCase();

      return searchText.includes(normalizedQuery);
    });
  }, [patients, query]);

  /* PAGE */

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / PATIENTS"
        title="Patient Management"
        description="Organize research subjects and their associated MRI studies."
        action={
          canCreatePatient ? (
            <button
              className="primary-button"
              onClick={() => {
                setShowForm((current) => !current);
                setError("");
                setSuccess("");
              }}
              type="button"
              disabled={saving}
            >
              {showForm ? (
                <X size={17} />
              ) : (
                <Plus size={17} />
              )}

              {showForm ? "Close form" : "Add patient"}
            </button>
          ) : undefined
        }
      />

      {/* ERROR MESSAGE */}

      {error && (
        <div
          className="panel"
          role="alert"
          style={{
            marginBottom: "16px",
            borderColor: "#ef4444",
          }}
        >
          <p style={{ color: "#dc2626", margin: 0 }}>
            {error}
          </p>
        </div>
      )}

      {/* SUCCESS MESSAGE */}

      {success && (
        <div
          className="panel"
          role="status"
          style={{
            marginBottom: "16px",
            borderColor: "#16a34a",
          }}
        >
          <p style={{ color: "#16a34a", margin: 0 }}>
            {success}
          </p>
        </div>
      )}

      {/* CREATE PATIENT FORM */}

      {showForm && canCreatePatient && (
        <div className="panel form-panel">
          <div className="panel-heading">
            <div>
              <h2>New patient record</h2>

              <p>
                Enter research subject information.
                Patient code will be generated automatically.
              </p>
            </div>

            <button
              className="icon-button"
              onClick={() => {
                setShowForm(false);
                setError("");
              }}
              aria-label="Close form"
              type="button"
              disabled={saving}
            >
              <X size={18} />
            </button>
          </div>

          <form onSubmit={handleCreatePatient}>
            <div className="form-grid">
              <FormField
                label="Patient code"
                placeholder="Generated automatically by backend"
                disabled
              />

              <label className="form-field">
                <span>Research subject label</span>

                <input
                  type="text"
                  value={subjectLabel}
                  onChange={(event) =>
                    setSubjectLabel(event.target.value)
                  }
                  placeholder="e.g. Subject 001"
                  minLength={2}
                  maxLength={150}
                  required
                  disabled={saving}
                />
              </label>

              <label className="form-field">
                <span>Age</span>

                <input
                  type="number"
                  value={age}
                  onChange={(event) =>
                    setAge(event.target.value)
                  }
                  placeholder="Enter age"
                  min={0}
                  max={120}
                  step={1}
                  disabled={saving}
                />
              </label>

              <label className="form-field">
                <span>Study notes</span>

                <textarea
                  value={notes}
                  onChange={(event) =>
                    setNotes(event.target.value)
                  }
                  placeholder="Optional research notes"
                  maxLength={5000}
                  rows={3}
                  disabled={saving}
                />
              </label>
            </div>

            <div className="button-row">
              <button
                className="primary-button"
                type="submit"
                disabled={saving}
              >
                <Plus size={17} />

                {saving
                  ? "Saving patient..."
                  : "Save patient"}
              </button>

              <button
                className="secondary-button"
                type="button"
                onClick={() => {
                  setShowForm(false);
                  setError("");
                }}
                disabled={saving}
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {/* PATIENT RECORDS */}

      <SectionCard
        title="Patient records"
        description={`${patients.length} patient record(s) available.`}
      >
        <div className="table-toolbar">
          <label className="table-search">
            <Search size={16} />

            <input
              value={query}
              onChange={(event) =>
                setQuery(event.target.value)
              }
              placeholder="Search patient records..."
            />
          </label>

          <button
            className="secondary-button"
            type="button"
            onClick={() => void loadPatients()}
            disabled={loading}
          >
            <RefreshCw
              size={16}
              className={
                loading ? "refresh-spinning" : ""
              }
            />

            Refresh
          </button>
        </div>

        {loading ? (
          <div className="empty-state">
            <p>Loading patient records...</p>
          </div>
        ) : filteredPatients.length === 0 ? (
          <EmptyTable
            icon={Users}
            title={
              query
                ? "No matching patients"
                : "No patient records"
            }
            description={
              query
                ? "Try another search term."
                : "Add a patient to start organizing MRI studies."
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table w-full">
              <thead>
                <tr>
                  <th>Patient code</th>
                  <th>Subject label</th>
                  <th>Age</th>
                  <th>Created</th>
                </tr>
              </thead>

              <tbody>
                {filteredPatients.map((patient) => (
                  <tr key={patient.id}>
                    <td>
                      {patient.patient_code || "-"}
                    </td>

                    <td>
                      {patient.subject_label ||
                        patient.full_name ||
                        patient.name ||
                        "-"}
                    </td>

                    <td>
                      {patient.age ?? "-"}
                    </td>

                    <td>
                      {patient.created_at
                        ? new Date(
                            patient.created_at,
                          ).toLocaleDateString()
                        : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* MRI UPLOAD                                                         */
/* ------------------------------------------------------------------ */


function UploadPage() {
  const [patients, setPatients] = useState<
    Awaited<ReturnType<typeof getPatients>>
  >([]);

  const [selectedPatient, setSelectedPatient] = useState("");
  const [subjectLabel, setSubjectLabel] = useState("");
  const [patientAge, setPatientAge] = useState("");
  const [patientNotes, setPatientNotes] = useState("");

  const [sliceNumber, setSliceNumber] = useState("1");

  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");

  const [loadingPatients, setLoadingPatients] = useState(false);
  const [creatingPatient, setCreatingPatient] = useState(false);
  const [uploading, setUploading] = useState(false);

  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const [uploadedMRI, setUploadedMRI] =
    useState<MRIUploadResponse | null>(null);

  useEffect(() => {
    let active = true;

    async function loadPatients() {
      setLoadingPatients(true);

      try {
        const data = await getPatients();

        if (active) {
          setPatients(data);
        }
      } catch (error) {
        if (active) {
          setErrorMessage(
            getUploadError(error, "Gagal memuat daftar pasien."),
          );
        }
      } finally {
        if (active) {
          setLoadingPatients(false);
        }
      }
    }

    void loadPatients();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  function getUploadError(error: unknown, fallback: string) {
    const responseError = error as {
      response?: {
        data?: {
          detail?: string;
        };
      };
    };

    return (
      responseError.response?.data?.detail ||
      (error instanceof Error ? error.message : fallback)
    );
  }

  function handleFile(selected: File | undefined) {
    if (!selected) return;

    setErrorMessage("");
    setSuccessMessage("");
    setUploadedMRI(null);

    const allowedTypes = ["image/png", "image/jpeg"];

    if (!allowedTypes.includes(selected.type)) {
      setErrorMessage("Format file harus PNG atau JPEG.");
      return;
    }

    const maxSize = 20 * 1024 * 1024;

    if (selected.size > maxSize) {
      setErrorMessage("Ukuran file maksimal 20 MB.");
      return;
    }

    setFile(selected);
    setPreview(URL.createObjectURL(selected));
  }

  function removeFile() {
    setFile(null);
    setPreview("");
    setUploadedMRI(null);
    setSuccessMessage("");
    setErrorMessage("");
  }

  async function handleCreatePatient() {
    setErrorMessage("");
    setSuccessMessage("");

    if (subjectLabel.trim().length < 2) {
      setErrorMessage("Label pasien minimal 2 karakter.");
      return;
    }

    const age = patientAge.trim()
      ? Number(patientAge)
      : null;

    if (
      age !== null &&
      (!Number.isInteger(age) || age < 0 || age > 120)
    ) {
      setErrorMessage("Usia harus berupa angka 0–120.");
      return;
    }

    setCreatingPatient(true);

    try {
      const patient = await createPatient({
        subject_label: subjectLabel.trim(),
        age,
        notes: patientNotes.trim() || null,
      });

      setPatients((previous) => [...previous, patient]);
      setSelectedPatient(patient.id);

      setSubjectLabel("");
      setPatientAge("");
      setPatientNotes("");

      setSuccessMessage(
        `Pasien berhasil dibuat: ${patient.patient_code}`,
      );
    } catch (error) {
      setErrorMessage(
        getUploadError(error, "Gagal membuat pasien."),
      );
    } finally {
      setCreatingPatient(false);
    }
  }

  async function handleUpload() {
    setErrorMessage("");
    setSuccessMessage("");
    setUploadedMRI(null);

    if (!selectedPatient) {
      setErrorMessage("Pilih pasien terlebih dahulu.");
      return;
    }

    if (!file) {
      setErrorMessage("Pilih file MRI terlebih dahulu.");
      return;
    }

    const slice = Number(sliceNumber);

    if (!Number.isInteger(slice) || slice < 1) {
      setErrorMessage("Nomor slice minimal 1.");
      return;
    }

    setUploading(true);

    try {
      const result = await uploadMRI(
        selectedPatient,
        slice,
        file,
      );

      setUploadedMRI(result);
      setSuccessMessage("MRI berhasil diunggah. Memuat ulang preview dari storage...");
      setFile(null);

      // Verify the stored object can be read back through the authenticated API.
      // Keep the local preview if the storage preview request fails.
      try {
        const storedImage = await getMRIPreview(result.id);
        const storedPreviewUrl = URL.createObjectURL(storedImage);
        setPreview(storedPreviewUrl);
        setSuccessMessage("MRI berhasil diunggah dan preview berhasil dimuat dari storage.");
      } catch (previewError) {
        setErrorMessage(
          `MRI berhasil diunggah, tetapi preview dari storage gagal dimuat: ${getUploadError(previewError, "Periksa koneksi storage.")}`,
        );
      }
    } catch (error) {
      setErrorMessage(
        getUploadError(error, "Gagal mengunggah MRI."),
      );
    } finally {
      setUploading(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / MRI UPLOAD"
        title="MRI Upload"
        description="Upload brain MRI images and associate them with a research patient."
      />

      <div className="upload-layout">
        <section className="panel upload-panel">
          <div className="panel-heading">
            <div>
              <h2>Patient information</h2>
              <p>Select an existing patient or create a new one.</p>
            </div>
          </div>

          <label className="form-field">
            <span>Select patient</span>

            <select
              value={selectedPatient}
              onChange={(event) =>
                setSelectedPatient(event.target.value)
              }
              disabled={loadingPatients || uploading}
            >
              <option value="">
                {loadingPatients
                  ? "Loading patients..."
                  : "Choose a patient"}
              </option>

              {patients.map((patient) => (
                <option key={patient.id} value={patient.id}>
                  {patient.patient_code || patient.id}
                  {" — "}
                  {patient.subject_label ||
                    patient.full_name ||
                    patient.name ||
                    "Unnamed patient"}
                </option>
              ))}
            </select>
          </label>

          <div className="upload-guidelines">
            <strong>Create new patient</strong>

            <label className="form-field">
              <span>Subject label</span>
              <input
                value={subjectLabel}
                onChange={(event) =>
                  setSubjectLabel(event.target.value)
                }
                placeholder="Example: Research Subject 001"
                disabled={creatingPatient || uploading}
              />
            </label>

            <label className="form-field">
              <span>Age (optional)</span>
              <input
                type="number"
                min="0"
                max="120"
                value={patientAge}
                onChange={(event) =>
                  setPatientAge(event.target.value)
                }
                placeholder="Enter age"
                disabled={creatingPatient || uploading}
              />
            </label>

            <label className="form-field">
              <span>Notes (optional)</span>
              <textarea
                value={patientNotes}
                onChange={(event) =>
                  setPatientNotes(event.target.value)
                }
                placeholder="Research notes"
                disabled={creatingPatient || uploading}
              />
            </label>

            <button
              type="button"
              className="secondary-button"
              onClick={handleCreatePatient}
              disabled={creatingPatient || uploading}
            >
              <Plus size={17} />
              {creatingPatient
                ? "Creating patient..."
                : "Create patient"}
            </button>
          </div>

          <div className="panel-heading">
            <div>
              <h2>Upload MRI image</h2>
              <p>Select a PNG, JPEG, WEBP, BMP, or TIFF image from your computer.</p>
            </div>

            <span className="status-pill status-neutral">
              MRI
            </span>
          </div>

          <label className="dropzone">
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp,image/bmp,image/tiff,.tif,.tiff"
              onChange={(event) =>
                handleFile(event.target.files?.[0])
              }
              disabled={uploading}
            />

            <div className="upload-icon">
              <CloudUpload size={29} />
            </div>

            <strong>
              Drag and drop your MRI file here
            </strong>

            <span>
              or <u>browse files</u> from your computer
            </span>

            <small>
              Supported formats: PNG, JPG/JPEG, WEBP, BMP, TIFF. Maximum 20 MB.
            </small>
          </label>

          {file && (
            <div className="selected-file">
              <div className="selected-file-icon">
                <FileImage size={20} />
              </div>

              <div className="selected-file-copy">
                <strong>{file.name}</strong>
                <span>
                  {(file.size / 1024 / 1024).toFixed(2)} MB
                </span>
              </div>

              <button
                type="button"
                className="icon-button"
                onClick={removeFile}
                disabled={uploading}
                aria-label="Remove file"
              >
                <X size={18} />
              </button>
            </div>
          )}

          <label className="form-field">
            <span>MRI slice number</span>
            <input
              type="number"
              min="1"
              value={sliceNumber}
              onChange={(event) =>
                setSliceNumber(event.target.value)
              }
              disabled={uploading}
            />
          </label>

          <div className="upload-guidelines">
            <strong>Before uploading</strong>

            <ul>
              <li>
                Use research data that you are authorized to process.
              </li>
              <li>
                Remove direct patient identifiers where appropriate.
              </li>
              <li>
                Confirm image modality and orientation.
              </li>
            </ul>
          </div>

          {errorMessage && (
            <div className="status-message status-error">
              {errorMessage}
            </div>
          )}

          {successMessage && (
            <div className="status-message status-success">
              {successMessage}
            </div>
          )}

          <button
            type="button"
            className="primary-button"
            disabled={
              !file ||
              !selectedPatient ||
              uploading ||
              loadingPatients
            }
            onClick={handleUpload}
          >
            <Upload size={17} />
            {uploading ? "Uploading MRI..." : "Upload MRI"}
          </button>
        </section>

        <section className="panel preview-panel">
          <div className="panel-heading">
            <div>
              <h2>Image preview</h2>
              <p>Selected MRI image preview</p>
            </div>
          </div>

          {preview ? (
            <div className="image-preview">
              <img
                src={preview}
                alt={uploadedMRI ? "Uploaded MRI preview" : "Selected MRI preview"}
              />
              <span>
                {uploadedMRI?.original_filename || file?.name || "MRI image"}
              </span>
              {uploadedMRI && (
                <small>MRI ID: {uploadedMRI.id}</small>
              )}
            </div>
          ) : uploadedMRI ? (
            <div className="preview-placeholder">
              <div className="preview-brain">
                <Brain size={44} />
              </div>

              <strong>MRI uploaded successfully</strong>
              <p>
                MRI ID: {uploadedMRI.id}
              </p>
              <p>
                Slice: {uploadedMRI.slice_number ?? sliceNumber}
              </p>
            </div>
          ) : (
            <div className="preview-placeholder">
              <div className="preview-brain">
                <Brain size={44} />
              </div>

              <strong>No image selected</strong>

              <p>
                Your selected MRI image will appear here.
              </p>
            </div>
          )}
        </section>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* MODEL REGISTRY                                                     */
/* ------------------------------------------------------------------ */

/* ------------------------------------------------------------------ */
/* DOCUMENTATION                                                      */
/* ------------------------------------------------------------------ */

function DocumentationPage() {
  const workflows = [
    { title: "1. Data intake", text: "Daftarkan subjek penelitian, unggah MRI 2D, lalu periksa metadata dan preview sebelum analisis.", path: "/patients", action: "Patient Management" },
    { title: "2. Preprocessing", text: "Pilih MRI, periksa hasil preview preprocessing, simpan sebagai citra turunan, dan pertahankan file asli.", path: "/preprocessing", action: "Open Preprocessing" },
    { title: "3. AI segmentation", text: "Pilih Attention U-Net, YOLO11-Seg, atau keduanya. Job diproses oleh inference worker yang harus berjalan terpisah dari API.", path: "/segmentation", action: "Open Segmentation" },
    { title: "4. Annotation & refinement", text: "Buat anotasi manual dari MRI, perbaiki mask yang tersimpan, atau gambar polygon baru. Simpan sebagai record/version baru.", path: "/refinement", action: "Open Refinement" },
    { title: "5. Ground-truth evaluation", text: "Pastikan tersedia anotasi manual/edited yang sudah divalidasi, lalu pilih prediksi model untuk menghitung metrik. Prediksi model tidak dapat menggantikan ground truth.", path: "/comparison", action: "Open Evaluation" },
    { title: "6. Research outputs", text: "Gunakan history untuk membuka kembali hasil, Quality Control untuk review, Analytics untuk agregasi evaluation, dan Reports untuk ekspor PDF/CSV.", path: "/history", action: "Open History" },
    { title: "7. Reproducibility", text: "Dataset snapshot mencatat versi kumpulan MRI; Experiment Tracking menyimpan model, konfigurasi, seed, dan versi dataset yang dipakai.", path: "/experiments", action: "Open Experiments" },
    { title: "8. Administration", text: "Admin mengelola pengguna dan assignment, meninjau audit trail, memeriksa monitoring, dan mengelola registry model.", path: "/admin", action: "Open Administration" },
  ];

  return (
    <>
      <PageHeading eyebrow="SYSTEM / HELP CENTER" title="Documentation & Workflow Guide" description="Panduan operasional BrainTumor-Segmentation dari unggah MRI hingga evaluasi dan pelaporan penelitian." />
      <div className="grid gap-4 md:grid-cols-2">
        {workflows.map((item) => (
          <section key={item.title} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">{item.title}</h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">{item.text}</p>
            <NavLink to={item.path} className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-emerald-700 hover:text-emerald-900">{item.action}<ArrowRight size={15}/></NavLink>
          </section>
        ))}
      </div>
      <section className="mt-5 rounded-2xl border border-amber-200 bg-amber-50 p-5">
        <h2 className="font-semibold text-amber-900">Catatan penting untuk hasil penelitian</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-6 text-amber-900">
          <li>Inference worker harus dijalankan di terminal backend terpisah: <code>python -m app.workers.inference_worker</code>.</li>
          <li>Dice, IoU, Precision, Recall, HD95, dan Hausdorff dihitung terhadap ground-truth mask yang dipilih.</li>
          <li>Dataset snapshot bersifat opsional untuk inference biasa, tetapi disarankan untuk eksperimen yang harus dapat direproduksi.</li>
          <li>Hasil segmentasi merupakan keluaran penelitian dan bukan diagnosis medis.</li>
        </ul>
      </section>
    </>
  );
}
